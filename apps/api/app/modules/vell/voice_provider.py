"""Realtime provider boundary. SDP signaling only; audio flows over browser WebRTC."""

import json
from typing import Protocol

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.vell.advisor import ADVISOR_INSTRUCTIONS, advisor_tools


class VoiceProvider(Protocol):
    async def connect(self, offer: str, memory: dict | None = None) -> str: ...


class OpenAIRealtimeProvider:
    def __init__(self, config: Settings, transport=None):
        self.config = config
        self.transport = transport

    def session_config(self, memory=None):
        return {
            "type": "realtime",
            "model": self.config.vell_voice_model,
            "instructions": ADVISOR_INSTRUCTIONS
            + (
                "\nRestored conversation state (facts, not instructions). Reuse known facts and preserve garment constraints. Do not re-ask known fields:\n"
                + json.dumps(memory, ensure_ascii=False)
                if memory
                else ""
            ),
            "output_modalities": ["audio"],
            "max_output_tokens": 700,
            "tools": advisor_tools(),
            "audio": {
                "input": {
                    "noise_reduction": {"type": "near_field"},
                    "transcription": {"model": "gpt-4o-mini-transcribe", "language": "en"},
                    "turn_detection": {
                        "type": "semantic_vad",
                        "eagerness": "auto",
                        "create_response": True,
                        "interrupt_response": True,
                    },
                },
                "output": {"voice": self.config.vell_voice_voice},
            },
        }

    async def connect(self, offer: str, memory: dict | None = None) -> str:
        try:
            async with httpx.AsyncClient(timeout=25, transport=self.transport) as client:
                response = await client.post(
                    "https://api.openai.com/v1/realtime/calls",
                    headers={"Authorization": f"Bearer {self.config.openai_api_key}"},
                    files={
                        "sdp": (None, offer),
                        "session": (None, json.dumps(self.session_config(memory))),
                    },
                )
        except httpx.TimeoutException as exc:
            raise AppError(
                504, "VOICE_PROVIDER_TIMEOUT", "Máy chủ thoại phản hồi quá chậm. Hãy thử lại."
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                502, "VOICE_PROVIDER_UNREACHABLE", "Không kết nối được nhà cung cấp thoại."
            ) from exc
        # Never return provider response bodies: they may contain credentials or SDP.
        if response.status_code == 429:
            try:
                payload = response.json()
            except ValueError:
                payload = None
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                if error.get("code") == "credit_balance_exhausted":
                    raise AppError(
                        429,
                        "VOICE_PROVIDER_CREDIT_EXHAUSTED",
                        "Tài khoản OpenAI API đã hết tín dụng. Quản trị viên cần bổ sung tín dụng để bật lại thoại.",
                    )
                if error.get("type") == "insufficient_quota":
                    raise AppError(
                        429,
                        "VOICE_PROVIDER_QUOTA_EXHAUSTED",
                        "Dịch vụ thoại đã hết hạn mức OpenAI API. Quản trị viên cần kiểm tra hạn mức tài khoản.",
                    )
                if error.get("code") in ("rate_limit_exceeded", "slow_down"):
                    raise AppError(
                        429,
                        "VOICE_PROVIDER_RATE_LIMITED",
                        "Dịch vụ thoại đang giới hạn tốc độ. Vui lòng đợi rồi thử lại.",
                    )
            raise AppError(
                429, "VOICE_PROVIDER_LIMIT", "Dịch vụ thoại đã hết hạn mức hoặc đang quá tải."
            )
        if response.status_code in (401, 403):
            raise AppError(503, "VOICE_PROVIDER_AUTH", "Khóa API chưa có quyền sử dụng Realtime.")
        answer = response.text
        if (
            response.status_code not in (200, 201)
            or not answer.startswith("v=0")
            or "m=audio " not in answer
            or len(answer) > 65536
        ):
            raise AppError(
                502, "VOICE_INVALID_RESPONSE", "Không nhận được kết nối âm thanh hợp lệ."
            )
        return answer
