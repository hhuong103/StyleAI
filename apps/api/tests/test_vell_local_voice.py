import asyncio
import base64
import io
import json
import subprocess
import wave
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


def test_local_speech_returns_wav(monkeypatch):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(b"\x00\x00" * 100)
    wav_bytes = audio.getvalue()

    def synthesize(command, **kwargs):
        assert command == ["espeak-ng", "--stdout", "-v", "en-us+f3", "-s", "155"]
        assert kwargs == {
            "input": b"Hello, I am Mira.",
            "capture_output": True,
            "timeout": 20,
            "check": True,
        }
        return subprocess.CompletedProcess(command, 0, stdout=wav_bytes)

    monkeypatch.setattr("app.modules.vell.local_voice.subprocess.run", synthesize)

    result = asyncio.run(LocalVoice().speech("Hello, I am Mira."))
    assert result["mime_type"] == "audio/wav"
    assert base64.b64decode(result["audio"]) == wav_bytes


@pytest.mark.parametrize(
    ("text", "presentation"),
    [
        ("Select a male model.", "MALE"),
        ("Choose a female model.", "FEMALE"),
        ("Switch to an androgynous model.", "ANDROGYNOUS"),
    ],
)
@pytest.mark.parametrize("memory", [None, {"fashion_preferences": {"outfit_category": "party"}}])
def test_local_chat_normalizes_tools_and_reuses_authorized_contract(text, presentation, memory):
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
                                "arguments": {"presentation": presentation},
                            }
                        }
                    ],
                }
            },
        )

    result = asyncio.run(
        LocalVoice(httpx.MockTransport(provider)).chat(
            [{"role": "user", "content": text}],
            memory,
        )
    )
    assert result["tool_calls"][0]["function"]["name"] == "select_model"
    assert json.loads(result["tool_calls"][0]["function"]["arguments"]) == {
        "presentation": presentation
    }


@pytest.mark.parametrize("text", ["Male", "I am female", "Suggest a male model outfit for a party"])
def test_local_chat_keeps_consultation_answers_local(text):
    def unexpected_request(request):
        pytest.fail("Consultation answers should not require the local LLM")

    result = asyncio.run(
        LocalVoice(httpx.MockTransport(unexpected_request)).chat(
            [{"role": "user", "content": text}],
            {"fashion_preferences": {"outfit_category": "party"}},
        )
    )
    assert result["tool_calls"][0]["function"]["name"] == "consult_wardrobe"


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
