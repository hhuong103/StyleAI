"""Local conversation and speech adapters, without external API credentials."""

import base64
import json
import re
import subprocess
import uuid

import httpx
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.errors import AppError
from app.modules.vell.advisor import ADVISOR_INSTRUCTIONS, grounded_recommendation
from app.modules.vell.occasion_intent import occasion_category
from app.modules.vell.openrouter_voice import OpenRouterVoice

LOCAL_ADVISOR_INSTRUCTIONS = """
You are Mira, VELL's English fashion advisor. Be warm, natural and concise.
Ask at most one main question. Use known conversation facts and never invent a
model, garment, price, brand, URL, stock state or AI result. Only describe data
returned by a tool. A queued try-on is pending, not complete. Never retry an
action automatically. Tool calls request authorized backend services; they do
not directly mutate data. For a studio consultation collect model presentation,
age, and outfit category. Ask about the dressing occasion only if unknown, then the user's
gender (male or female), then age, height in centimeters, and weight in kilograms.
Ask one missing fact per turn. Recommend only when all five facts are known.
Do not ask about color or mention colors in your recommendation.
Extract every explicit fact from each utterance, not just the answer you expected.
Map the occasion to a VELL category. "Suggest an outfit for a party" supplies
category party: do not ask the occasion again. A casual outfit for a party is
still party. Preserve known facts across follow-ups; ask only what is missing.
Do not ask for budget. Use consult_wardrobe for this consultation,
get_studio_context before current-selection actions, request_try_on only after
an explicit try-on request, and the matching price/link/save/replace tool only
when explicitly requested. Keep replies easy to understand when spoken.
""".strip()


def _selecting_model(text):
    return re.search(
        r"\b(?:select|choose|switch\s+to)\s+(?:(?:a|an|the)\s+)?"
        r"(?:(?:male|female|androgynous)\s+)?model\b",
        text,
        re.IGNORECASE,
    )


def _tools_for_turn(tools, messages):
    """Limit CPU prompt size without removing any supported website command."""
    user_text = " ".join(
        str(row.get("content", "")) for row in messages if row.get("role") == "user"
    ).lower()
    names: set[str] = set()
    groups = {
        "consult_wardrobe": (
            "outfit",
            "wear",
            "style",
            "fashion",
            "occasion",
            "color",
            "budget",
            "model",
            "male",
            "female",
            "man",
            "woman",
            "travel",
            "date",
            "party",
            "formal",
            "casual",
            "street",
            "athletic",
            "sleep",
        ),
        "recommend_outfits": ("verified catalog", "catalog shopping", "real products"),
        "select_model": ("select model", "choose model", "male model", "female model"),
        "get_studio_context": ("this", "current", "selected", "try", "change", "replace", "keep"),
        "request_try_on": ("try on", "try it", "wear it"),
        "start_virtual_tryon": ("try on", "try it", "wear it"),
        "contextual_outfit_action": (
            "second",
            "third",
            "current",
            "this",
            "change",
            "replace",
            "keep",
        ),
        "replace_garment": ("change", "replace", "swap", "keep"),
        "get_outfit_price": ("price", "cost", "how much"),
        "get_product_link": ("buy", "purchase", "product link", "shop link"),
        "save_outfit": ("save", "library", "favorite"),
        "remember_outfit_recommendations": ("recommend", "suggest", "options", "looks"),
        "update_style_brief": ("remember", "preference", "prefer", "budget"),
    }
    for name, phrases in groups.items():
        if any(phrase in user_text for phrase in phrases):
            names.add(name)
    if _selecting_model(user_text):
        names.add("select_model")
    return [tool for tool in tools if tool["function"]["name"] in names]


def _last_measurement(pattern, text):
    """Use the latest stated value, excluding explicitly negated measurements."""
    matches = [
        match
        for match in re.finditer(pattern, text)
        if not re.search(r"\b(?:not|isn't|isn’t|wasn't|wasn’t)\s*$", text[: match.start()])
    ]
    return matches[-1] if matches else None


def _consultation_arguments(text, memory):
    """Merge explicit facts from this turn with the persisted consultation brief."""
    lowered = text.lower()
    saved = (memory or {}).get("fashion_preferences") or {}
    # Whisper can transcribe the one-word answer "male" as its homophone
    # "mail". Resolve only a bounded answer to the pending gender question;
    # never reinterpret email requests or change an already confirmed gender.
    awaiting_gender = saved.get("outfit_category") not in (None, "all") and (
        saved.get("model_presentation") not in ("MALE", "FEMALE")
    )
    if awaiting_gender and re.fullmatch(
        r"\s*(?:(?:i am|i'm|i’m)(?:\s+a)?\s+)?mail(?:\s+please)?[.!?,\s]*",
        lowered,
    ):
        lowered = "male"
    explicit = {}
    if any(term in lowered for term in ("gender neutral", "androgynous", "non-binary")):
        explicit["model_presentation"] = "ANDROGYNOUS"
    elif re.search(r"\b(female|woman|women)\b", lowered):
        explicit["model_presentation"] = "FEMALE"
    elif re.search(r"\b(male|man|men)\b", lowered):
        explicit["model_presentation"] = "MALE"

    category = occasion_category(text)
    if category is not None:
        explicit["outfit_category"] = category
    elif re.search(
        r"\b(?:for\s+(?:a|an|the|my)\s+|going to\s+|occasion\b|"
        r"(?:outfit|clothes|clothing|something|wear)\s+for\b)",
        lowered,
    ) and not re.search(r"\b(?:save|buy|price|link|keep|replace|try on)\b", lowered):
        # A new event needs clarification; clothing refinements retain context.
        explicit["outfit_category"] = "all"
    elif not saved.get("outfit_category") and re.search(
        r"\b(?:outfit|clothes|clothing|wear|dressing)\b", lowered
    ):
        explicit["outfit_category"] = "all"

    age_range = re.search(r"\b(\d{2})\s*(?:-|to)\s*(\d{2})\b", lowered)
    age = re.search(
        r"\b(?:i am|i'm|aged?|age is)\s*(?:a\s+)?(\d{2})\b"
        r"(?!\s*(?:kg|kilograms?|kilos?|cm|centimeters?|centimetres?|m|meters?|metres?)\b)",
        lowered,
    )
    age_years = re.search(r"\b(\d{2})\s*(?:years? old|yo)\b", lowered)
    age_answer = re.fullmatch(r"[\s,.]*(\d{2})(?:[\s,]+(?:female|male|woman|man))?[\s.!]*", lowered)
    decade = re.search(r"\b(twenties|thirties|forties|fifties|sixties|\d{2}s)\b", lowered)
    if age_range:
        explicit["age_group"] = f"{age_range.group(1)}-{age_range.group(2)}"
    elif age:
        explicit["age_group"] = age.group(1)
    elif age_years:
        explicit["age_group"] = age_years.group(1)
    elif age_answer:
        explicit["age_group"] = age_answer.group(1)
    elif decade:
        words = {
            "twenties": "20s",
            "thirties": "30s",
            "forties": "40s",
            "fifties": "50s",
            "sixties": "60s",
        }
        explicit["age_group"] = words.get(decade.group(1), decade.group(1))

    height = _last_measurement(
        r"\b(\d{3}(?:\.\d+)?|[12]\.\d{1,2})\s*(cm|centimeters?|centimetres?|m|meters?|metres?)\b",
        lowered,
    )
    weight = _last_measurement(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:kg|kilograms?|kilos?)\b", lowered)
    if height and height.group(2) in ("m", "meter", "meters", "metre", "metres"):
        height_value = round(float(height.group(1)) * 100, 1)
    else:
        height_value = float(height.group(1)) if height else None
    if height_value is not None and 100 <= height_value <= 250:
        explicit["height_cm"] = height_value
    if weight and 25 <= float(weight.group(1)) <= 350:
        explicit["weight_kg"] = float(weight.group(1))
    numeric = re.fullmatch(r"\s*(\d{2,3}(?:\.\d+)?)[.!?\s]*", lowered)
    if numeric and saved.get("age_group"):
        value = float(numeric.group(1))
        if not saved.get("height_cm") and 100 <= value <= 250:
            explicit["height_cm"] = value
            explicit.pop("age_group", None)
        elif saved.get("height_cm") and not saved.get("weight_kg") and 25 <= value <= 350:
            explicit["weight_kg"] = value
            explicit.pop("age_group", None)
    # Only "formal" is a known STT confusion for a gender answer. The old
    # blanket guard discarded valid corrections such as "party" and "sleep",
    # keeping a stale formal category throughout the rest of the consultation.
    # Explicit event changes ("actually formal", "for formal") still work.
    if (
        awaiting_gender
        and saved.get("outfit_category") != "formal"
        and explicit.get("outfit_category") == "formal"
        and re.fullmatch(
            r"\s*(?:(?:i am|i'm|i’m)(?:\s+a)?\s+)?formal(?:\s+please)?[.!?,\s]*",
            lowered,
        )
    ):
        explicit.pop("outfit_category", None)
    color_answers = re.findall(
        r"\b(black|white|beige|grey|gray|navy|blue|green|red|brown|pink|purple|ivory|sage|yellow|orange|cream|silver|gold)\b",
        lowered,
    )
    if color_answers and not re.search(r"\b(?:no|not|avoid|without|don't)\b", lowered):
        explicit["colors"] = list(dict.fromkeys(color_answers))
    elif re.search(r"\b(?:skip|any colou?r|no preference|no colou?r preference)\b", lowered):
        explicit["colors"] = []
    arguments = {
        key: saved[key]
        for key in (
            "model_name",
            "model_presentation",
            "age_group",
            "outfit_category",
            "height_cm",
            "weight_kg",
        )
        if saved.get(key)
    }
    if saved.get("colors") is not None:
        arguments["colors"] = saved["colors"]
    if (arguments.get("model_name") or "").strip().casefold() == "mira":
        arguments.pop("model_name")
    if "model_presentation" in explicit:
        arguments.pop("model_name", None)
    arguments.update(explicit)
    core = ("model_name", "model_presentation", "age_group", "outfit_category")
    active = bool(explicit) or (
        bool(arguments)
        and not (
            (arguments.get("model_name") or arguments.get("model_presentation"))
            and arguments.get("age_group")
            and arguments.get("height_cm")
            and arguments.get("weight_kg")
            and arguments.get("outfit_category")
        )
    )
    return arguments if active and any(arguments.get(key) for key in core) else None


def _tool_result_reply(message):
    if message.get("role") != "tool":
        return None
    try:
        result = json.loads(message.get("content") or "{}")
    except (TypeError, ValueError):
        return None
    status = result.get("status")
    if status == "clarification_required" and result.get("next_question"):
        return str(result["next_question"])
    if status == "recommended":
        outfits = result.get("outfits") or []
        labels = [str(outfit.get("label")) for outfit in outfits[:3] if outfit.get("label")]
        model = result.get("model_name")
        found = ", ".join(labels)
        if found:
            return f"I found {found} for {model}. The first matching look is selected in VELL."
        return f"I found matching VELL outfits for {model}. The first look is selected."
    if status == "no_matching_model":
        return str(
            result.get("next_question")
            or "I couldn't find a matching VELL model. Which other model would you like?"
        )
    if status == "no_matching_outfits":
        return "I couldn't find an outfit in that category for the selected model. Which other category would you like?"
    return None


class LocalVoice(OpenRouterVoice):
    async def chat(self, messages, memory):
        grounded = grounded_recommendation(messages[-1]) if messages else None
        if grounded:
            return grounded
        direct_reply = _tool_result_reply(messages[-1]) if messages else None
        if direct_reply:
            return {"role": "assistant", "content": direct_reply, "tool_calls": []}
        latest_user = next(
            (
                str(row.get("content", ""))
                for row in reversed(messages)
                if row.get("role") == "user"
            ),
            "",
        )
        # Selecting a studio model is a command, even when its presentation
        # also looks like an answer to the consultation's gender question.
        arguments = (
            None if _selecting_model(latest_user) else _consultation_arguments(latest_user, memory)
        )
        if arguments:
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": "consult_wardrobe",
                            "arguments": json.dumps(arguments),
                        },
                    }
                ],
            }
        return await super().chat(messages, memory)

    async def request(self, path, payload):
        if path != "chat/completions":
            raise AppError(503, "VOICE_LOCAL_UNSUPPORTED", "Tác vụ thoại chưa được hỗ trợ.")
        source_messages = payload["messages"]
        selected_tools = _tools_for_turn(payload["tools"], source_messages)
        messages = []
        tool_names = {}
        for row in payload["messages"]:
            message = dict(row)
            if message.get("role") == "system":
                # Shorten instructions, not the appended conversation facts.
                # Replacing the whole system message erased the saved brief on
                # every Ollama fallback turn, allowing repeated intake questions.
                message["content"] = str(message.get("content", "")).replace(
                    ADVISOR_INSTRUCTIONS, LOCAL_ADVISOR_INSTRUCTIONS, 1
                )
            if message.get("tool_calls"):
                tool_names.update(
                    {call["id"]: call["function"]["name"] for call in message["tool_calls"]}
                )
                message["tool_calls"] = [
                    {
                        "type": "function",
                        "function": {
                            "name": call["function"]["name"],
                            "arguments": json.loads(call["function"]["arguments"]),
                        },
                    }
                    for call in message["tool_calls"]
                ]
            call_id = message.pop("tool_call_id", None)
            if call_id in tool_names:
                message["tool_name"] = tool_names[call_id]
            messages.append(message)
        try:
            # Intake bypasses inference. Other requests must fit the voice
            # service's 18-second wall-clock budget, including streamed reads.
            async with httpx.AsyncClient(timeout=18, transport=self.transport) as client:
                response = await client.post(
                    settings.vell_local_llm_url + "/api/chat",
                    json={
                        "model": settings.vell_local_llm_model,
                        "messages": messages,
                        "tools": selected_tools,
                        "stream": False,
                        "think": False,
                        # The advisor is deliberately concise. Bounding output
                        # keeps CPU inference inside the browser turn timeout.
                        "options": {
                            "num_ctx": 8192,
                            "num_predict": 120,
                            "num_thread": 8,
                            "temperature": 0.4,
                        },
                    },
                )
        except httpx.TimeoutException as exc:
            raise AppError(
                504,
                "VOICE_CHAT_TIMEOUT",
                "Model Mira trên máy chưa trả lời kịp trong 18 giây. Hãy kiểm tra dịch vụ Ollama.",
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                503,
                "VOICE_LOCAL_UNREACHABLE",
                "Model Mira trên máy chưa phản hồi. Hãy kiểm tra dịch vụ Ollama.",
            ) from exc
        if not response.is_success:
            raise AppError(
                503,
                "VOICE_LOCAL_NOT_READY",
                "Model Mira chưa sẵn sàng. Hãy kiểm tra model Ollama đã tải.",
            )
        try:
            message = response.json()["message"]
            calls = []
            for call in message.get("tool_calls", []):
                function = call["function"]
                calls.append(
                    {
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": function["name"],
                            "arguments": json.dumps(function["arguments"]),
                        },
                    }
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": message.get("content", ""),
                                "tool_calls": calls,
                            }
                        }
                    ]
                },
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise AppError(
                502, "VOICE_LOCAL_RESPONSE", "Model Mira trả về phản hồi không hợp lệ."
            ) from exc

    async def speech(self, text):
        def synthesize():
            try:
                response = subprocess.run(
                    ["espeak-ng", "--stdout", "-v", "en-us+f3", "-s", "155"],
                    input=text.encode(),
                    capture_output=True,
                    timeout=20,
                    check=True,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise AppError(
                    503, "VOICE_LOCAL_SPEECH", "Không tạo được giọng đọc trên máy."
                ) from exc
            if not response.stdout.startswith(b"RIFF"):
                raise AppError(502, "VOICE_LOCAL_SPEECH", "Âm thanh trên máy không hợp lệ.")
            return {"audio": base64.b64encode(response.stdout).decode(), "mime_type": "audio/wav"}

        return await run_in_threadpool(synthesize)
