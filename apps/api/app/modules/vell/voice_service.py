import asyncio
import json
import logging
import re
import threading
import time
import uuid
from collections import deque

from app.core.config import settings
from app.core.errors import AppError
from app.modules.vell.advisor import ADVISOR_VERSION, advisor_tools
from app.modules.vell.openrouter_voice import CHAT_MODEL, SPEECH_VOICE, OpenRouterVoice
from app.modules.vell.voice_provider import OpenAIRealtimeProvider, VoiceProvider

_attempts: dict[str, deque] = {}
_lock = threading.Lock()
logger = logging.getLogger("styleai.voice")
CHAT_TIMEOUT_SECONDS = 18


def uses_openrouter():
    return bool(settings.openrouter_api_key)


def uses_local():
    return settings.vell_voice_provider == "local"


def uses_turns():
    return uses_local() or uses_openrouter()


def get_turn_provider():
    if uses_local():
        from app.modules.vell.local_voice import LocalVoice

        return LocalVoice()
    return OpenRouterVoice()


def uses_neural_speech():
    return uses_openrouter() and (not uses_local() or settings.vell_local_tts_provider == "auto")


def uses_cloud_chat():
    return uses_openrouter() and (not uses_local() or settings.vell_local_chat_provider == "auto")


async def chat(messages, memory):
    # Intake is resolved from the actual user turn before provider-generated tools.
    from app.modules.vell.local_voice import _consultation_arguments, _tool_result_reply

    # A provider must not replace a validated next question with its own intake
    # script. This applies to cloud chat as well as the local adapter.
    if messages and messages[-1].get("role") == "tool":
        grounded = _tool_result_reply(messages[-1])
        if grounded and messages[-1].get("tool_call_id") in {
            call.get("id")
            for message in messages[:-1]
            if message.get("role") == "assistant"
            for call in message.get("tool_calls", [])
            if call.get("function", {}).get("name") == "consult_wardrobe"
        }:
            from app.modules.vell.advisor import grounded_recommendation

            return grounded_recommendation(messages[-1]) or {
                "role": "assistant",
                "content": grounded,
                "tool_calls": [],
            }

    # Recover user-stated facts if an earlier command was interrupted or the
    # memory snapshot is incomplete. Assistant text is never evidence. Saved
    # facts win over older turns; the current turn can explicitly correct them.
    recovered = {}
    for message in messages[:-1]:
        if message.get("role") == "user":
            facts = _consultation_arguments(
                str(message.get("content", "")), {"fashion_preferences": recovered}
            )
            if facts:
                recovered.update(facts)
    saved = (memory or {}).get("fashion_preferences") or {}
    recovered.update(
        {
            key: value
            for key, value in saved.items()
            if value is not None
            and not (
                key == "outfit_category"
                and value == "all"
                and recovered.get(key) not in (None, "all")
            )
        }
    )
    memory = {**(memory or {}), "fashion_preferences": recovered}

    if messages and messages[-1].get("role") == "user":
        args = _consultation_arguments(str(messages[-1].get("content", "")), memory)
        if args:
            logger.info(
                "mira_chat route=intake category=%s", args.get("outfit_category", "unknown")
            )
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {"name": "consult_wardrobe", "arguments": json.dumps(args)},
                    }
                ],
            }
        # Greetings have no styling facts to extract. Sending them to the CPU LLM
        # previously cost up to 75 seconds just to repeat the opening question.
        introduction = re.fullmatch(
            r"\s*(?:(?:hi|hello|hey)(?:\s+mira)?[.!?,\s]+)?"
            r"(?:my name is|this is|i am|i['’]m)\s+"
            r"(?P<name>[A-Za-z][A-Za-z'’-]{0,29}(?:\s+[A-Za-z][A-Za-z'’-]{0,29})?)"
            r"[.!?,\s]*",
            str(messages[-1].get("content", "")),
            re.IGNORECASE,
        )
        # Do not swallow short requests or descriptions as a person's name.
        if introduction and not set(introduction["name"].lower().split()) & {
            "looking",
            "wearing",
            "going",
            "ready",
            "not",
            "a",
            "an",
            "the",
            "hungry",
            "tired",
            "here",
            "back",
            "interested",
            "trying",
            "wondering",
        }:
            return {
                "role": "assistant",
                "content": (
                    f"Nice to meet you, {introduction['name']}! What occasion are you dressing for?"
                ),
                "tool_calls": [],
            }
        if re.fullmatch(
            r"\s*(?:hi|hello|hey|good morning|good afternoon|good evening)(?:\s+mira)?[.!?,\s]*",
            str(messages[-1].get("content", "")),
            re.IGNORECASE,
        ):
            return {
                "role": "assistant",
                "content": "Hi! Tell me what you'd like to wear and where you're going.",
                "tool_calls": [],
            }
    provider = OpenRouterVoice() if uses_cloud_chat() else get_turn_provider()
    try:
        logger.info("mira_chat route=language_model")
        response = await asyncio.wait_for(
            provider.chat(messages, memory), timeout=CHAT_TIMEOUT_SECONDS
        )
        # Provider tools are proposals, never evidence of what the user said.
        # An unrecognized utterance used to let the LLM invent a category (often
        # formal), which then persisted across all subsequent age/gender turns.
        last_user = next(
            (str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), ""
        )
        evidence = _consultation_arguments(last_user, memory)
        saved = (memory or {}).get("fashion_preferences") or {}
        for call in response.get("tool_calls") or []:
            function = call.get("function") or {}
            if function.get("name") in {"consult_wardrobe", "update_style_brief"}:
                # Only replay user-derived facts or already persisted answers.
                # Never accept invented age, gender or occasion from inference.
                allowed = (
                    evidence
                    if evidence is not None
                    else {
                        k: saved[k]
                        for k in (
                            "model_presentation",
                            "age_group",
                            "outfit_category",
                            "height_cm",
                            "weight_kg",
                        )
                        if saved.get(k)
                    }
                )
                function["name"] = "consult_wardrobe"
                function["arguments"] = json.dumps(allowed)
        return response
    except TimeoutError as exc:
        raise AppError(
            504,
            "VOICE_CHAT_TIMEOUT",
            "Dịch vụ AI của Mira đang phản hồi chậm. Vui lòng thử lại sau giây lát.",
        ) from exc


async def synthesize(text: str):
    provider = get_turn_provider()
    if uses_local() and uses_neural_speech():
        try:
            return await OpenRouterVoice().speech(text)
        except AppError:
            # Preserve local voice output when credentials, credits or connectivity fail.
            pass
    return await provider.speech(text)


def public_config():
    reasons = []
    routed = uses_turns()
    if not settings.vell_voice_enabled:
        reasons.append("VOICE_DISABLED")
    if not routed and not settings.openai_api_key:
        reasons.append("PROVIDER_KEY_MISSING")
    if not routed and (not settings.vell_voice_model or not settings.vell_voice_voice):
        reasons.append("PROVIDER_CONFIG_MISSING")
    return {
        "implemented": True,
        "advisor_version": ADVISOR_VERSION,
        "advisor_tools": [tool["name"] for tool in advisor_tools()],
        "configured": not reasons,
        "provider": "local" if uses_local() else "openrouter" if routed else "openai",
        "transport": "push_to_talk" if routed else "webrtc",
        "transcription_provider": "local_faster_whisper" if routed else "openai",
        "transcription_model": settings.vell_stt_model if routed else "gpt-4o-mini-transcribe",
        "language": "en",
        "chat_provider": "openrouter"
        if uses_cloud_chat()
        else "ollama"
        if uses_local()
        else "openai",
        "model": CHAT_MODEL
        if uses_cloud_chat()
        else settings.vell_local_llm_model
        if uses_local()
        else settings.vell_voice_model,
        "voice": SPEECH_VOICE
        if uses_neural_speech()
        else "en-us+f3"
        if uses_local()
        else settings.vell_voice_voice,
        "turn_detection": "manual" if routed else "semantic_vad",
        "interrupt_response": not routed,
        "authentication_required": True,
        "transcript_storage": "browser_memory",
        "conversation_memory_storage": "postgresql",
        "reasons": reasons,
        "max_session_seconds": 600,
    }


def get_provider() -> VoiceProvider:
    return OpenAIRealtimeProvider(settings)


def check_config():
    if not public_config()["configured"]:
        raise AppError(
            503,
            "VOICE_NOT_CONFIGURED",
            "Voice AI chưa được cấu hình. Cần bật VELL_VOICE_ENABLED và cấu hình OPENAI_API_KEY trên máy chủ.",
        )


def limit(user_id: str, per_minute=5, per_hour=20):
    now = time.monotonic()
    with _lock:
        for key in list(_attempts):
            while _attempts[key] and _attempts[key][0] < now - 3600:
                _attempts[key].popleft()
            if not _attempts[key]:
                del _attempts[key]
        if user_id not in _attempts and len(_attempts) >= 2048:
            raise AppError(429, "VOICE_BUSY", "Dịch vụ thoại đang bận. Hãy thử lại sau.")
        bucket = _attempts.setdefault(user_id, deque())
        if len(bucket) >= per_hour or sum(t > now - 60 for t in bucket) >= per_minute:
            raise AppError(
                429, "VOICE_RATE_LIMITED", "Bạn đã mở quá nhiều phiên thoại. Hãy thử lại sau."
            )
        bucket.append(now)


async def connect(user_id: str, offer: str, provider: VoiceProvider, memory=None):
    check_config()
    if uses_turns():
        raise AppError(409, "VOICE_TRANSPORT_CHANGED", "Hãy tải lại VELL để dùng thoại OpenRouter.")
    limit(user_id)
    answer = (
        await provider.connect(offer, memory=memory)
        if memory is not None
        else await provider.connect(offer)
    )
    return {"sdp": answer, "type": "answer"}
