import asyncio
import json
from dataclasses import replace

import httpx
import pytest

from app.core.config import settings
from app.core.errors import AppError
from app.modules.vell import voice_service
from app.modules.vell.local_voice import LocalVoice


def test_local_config_needs_no_paid_key(monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            settings,
            vell_voice_enabled=True,
            vell_voice_provider="local",
            openai_api_key="",
            openrouter_api_key="",
        ),
    )
    config = voice_service.public_config()
    assert config["configured"] is True
    assert config["provider"] == "local"
    assert config["transcription_provider"] == "local_faster_whisper"
    assert isinstance(voice_service.get_turn_provider(), LocalVoice)


def test_local_speech_is_real_wav():
    import base64

    result = asyncio.run(LocalVoice().speech("Hello, I am Mira."))
    assert result["mime_type"] == "audio/wav"
    assert base64.b64decode(result["audio"]).startswith(b"RIFF")


def test_local_chat_normalizes_tools_and_reuses_authorized_contract():
    def provider(request):
        assert request.url.path == "/api/chat"
        data = json.loads(request.content)
        assert data["think"] is False
        assert data["stream"] is False
        assert any(tool["function"]["name"] == "select_model" for tool in data["tools"])
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "select_model",
                                "arguments": {"presentation": "MALE"},
                            }
                        }
                    ],
                }
            },
        )

    result = asyncio.run(
        LocalVoice(httpx.MockTransport(provider)).chat(
            [{"role": "user", "content": "Select a male model."}],
            None,
        )
    )
    assert result["tool_calls"][0]["function"]["name"] == "select_model"
    assert json.loads(result["tool_calls"][0]["function"]["arguments"]) == {"presentation": "MALE"}


def test_local_model_missing_reports_actionable_error():
    transport = httpx.MockTransport(lambda _: httpx.Response(404))
    with pytest.raises(AppError) as error:
        asyncio.run(
            LocalVoice(transport).chat(
                [{"role": "user", "content": "Hello"}],
                None,
            )
        )
    assert error.value.code == "VOICE_LOCAL_NOT_READY"
