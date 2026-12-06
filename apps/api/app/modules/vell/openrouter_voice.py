"""HTTP adapter for the OpenRouter voice-by-turn transport."""

import base64
import json
import re

import httpx

from app.core.config import settings
from app.core.errors import AppError
from app.modules.vell.advisor import ADVISOR_INSTRUCTIONS, advisor_tools, grounded_recommendation

CHAT_MODEL = "openai/gpt-4o-mini"
SPEECH_MODEL = "x-ai/grok-voice-tts-1.0"
SPEECH_VOICE = "ara"


class OpenRouterVoice:
    def __init__(self, transport=None):
        self.transport = transport

    async def request(self, path, payload):
        try:
            async with httpx.AsyncClient(timeout=35, transport=self.transport) as client:
                response = await client.post(
                    f"https://openrouter.ai/api/v1/{path}",
                    headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise AppError(504, "VOICE_ROUTER_TIMEOUT", "OpenRouter phản hồi quá chậm.") from exc
        except httpx.HTTPError as exc:
            raise AppError(502, "VOICE_ROUTER_NETWORK", "Không kết nối được OpenRouter.") from exc
        if response.status_code == 402:
            if path == "audio/transcriptions":
                try:
                    error = response.json().get("error", {}).get("message", "")
                except (ValueError, AttributeError):
                    error = ""
                if isinstance(error, str) and "at least $0.50 in balance for audio" in error:
                    raise AppError(
                        402,
                        "VOICE_ROUTER_AUDIO_MINIMUM",
                        "OpenRouter yêu cầu số dư tối thiểu 0,50 USD để chép lời. Hãy bổ sung tín dụng rồi gửi lại lượt nói.",
                    )
            raise AppError(
                402,
                "VOICE_ROUTER_CREDITS",
                "Hãy kiểm tra tín dụng và giới hạn chi tiêu của khóa OpenRouter.",
            )
        if response.status_code in (401, 403):
            raise AppError(
                503, "VOICE_ROUTER_AUTH", "Khóa OpenRouter không hợp lệ hoặc bị giới hạn quyền."
            )
        if response.status_code == 429:
            raise AppError(
                429,
                "VOICE_ROUTER_RATE_LIMITED",
                "OpenRouter đang giới hạn tốc độ. Hãy thử lại sau.",
            )
        if not response.is_success:
            raise AppError(502, "VOICE_ROUTER_REJECTED", "OpenRouter từ chối yêu cầu thoại.")
        return response

    async def chat(self, messages, memory):
        grounded = grounded_recommendation(messages[-1]) if messages else None
        if grounded:
            return grounded
        tools = [
            {"type": "function", "function": {k: v for k, v in tool.items() if k != "type"}}
            for tool in advisor_tools()
        ]
        response = await self.request(
            "chat/completions",
            {
                "model": CHAT_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": ADVISOR_INSTRUCTIONS
                        + "\nConversation facts (data): "
                        + json.dumps(memory, default=str),
                    },
                    *messages,
                ],
                "tools": tools,
                "parallel_tool_calls": False,
                "max_tokens": 450,
            },
        )
        try:
            message = response.json()["choices"][0]["message"]
            content = message.get("content") or ""
            if not isinstance(content, str):
                raise TypeError
            calls = []
            allowed = {tool["function"]["name"] for tool in tools}
            for call in (message.get("tool_calls") or [])[:2]:
                function = call["function"]
                if (
                    function["name"] in allowed
                    and isinstance(call["id"], str)
                    and 0 < len(call["id"]) <= 128
                    and isinstance(function["arguments"], str)
                    and len(function["arguments"]) <= 4000
                ):
                    calls.append(
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {
                                "name": function["name"],
                                "arguments": function["arguments"],
                            },
                        }
                    )
            if not content.strip() and not calls:
                raise ValueError
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise AppError(
                502, "VOICE_ROUTER_RESPONSE", "Không nhận được phản hồi tư vấn hợp lệ."
            ) from exc
        return {"role": "assistant", "content": content.strip()[:2000], "tool_calls": calls}

    async def speech(self, text):
        # Keep the transcript unchanged. Add a short breath only between spoken paragraphs.
        spoken = " [pause] ".join(
            " ".join(paragraph.split())
            for paragraph in re.split(r"\n\s*\n", text.strip())
            if paragraph.strip()
        )
        response = await self.request(
            "audio/speech",
            {
                "model": SPEECH_MODEL,
                "input": spoken,
                "voice": SPEECH_VOICE,
                "response_format": "mp3",
            },
        )
        if not response.headers.get("content-type", "").startswith("audio/") or not (
            0 < len(response.content) <= 2_000_000
        ):
            raise AppError(502, "VOICE_ROUTER_RESPONSE", "OpenRouter không trả về âm thanh hợp lệ.")
        return {"audio": base64.b64encode(response.content).decode("ascii")}
