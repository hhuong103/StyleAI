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
from app.modules.vell.local_voice import LocalVoice, _consultation_arguments


@pytest.mark.parametrize(
    "utterance",
    ["Hi Mira, I'm Phil.", "Hi Mira. I’m Phil!", "My name is Phil", "I'm Phil"],
)
def test_introduction_replies_without_language_model(monkeypatch, utterance):
    def unexpected_provider():
        pytest.fail("A simple introduction must not invoke the language model")

    monkeypatch.setattr(voice_service, "get_turn_provider", unexpected_provider)
    monkeypatch.setattr(voice_service, "uses_cloud_chat", lambda: False)
    reply = asyncio.run(voice_service.chat([{"role": "user", "content": utterance}], None))
    assert reply["content"] == "Nice to meet you, Phil! What occasion are you dressing for?"
    assert reply["tool_calls"] == []


def test_introduction_with_occasion_still_extracts_styling_facts():
    reply = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": "Hi Mira, I'm Phil. I need an outfit for a party."}],
            None,
        )
    )
    call = reply["tool_calls"][0]["function"]
    assert call["name"] == "consult_wardrobe"
    assert json.loads(call["arguments"])["outfit_category"] == "party"


@pytest.mark.parametrize("utterance", ["I'm looking for advice", "I'm ready", "I'm not Phil"])
def test_non_introduction_still_reaches_provider(monkeypatch, utterance):
    class Provider:
        async def chat(self, messages, memory):
            return {"role": "assistant", "content": "How can I help?", "tool_calls": []}

    monkeypatch.setattr(voice_service, "uses_cloud_chat", lambda: False)
    monkeypatch.setattr(voice_service, "get_turn_provider", Provider)
    reply = asyncio.run(voice_service.chat([{"role": "user", "content": utterance}], None))
    assert reply["content"] == "How can I help?"


def test_spoken_intake_extracts_all_facts_and_preserves_them_on_correction():
    facts = _consultation_arguments(
        "I am female, 28 years old, 165 cm and 55 kg. I need an outfit for a party.",
        None,
    )
    assert facts == {
        "model_presentation": "FEMALE",
        "age_group": "28",
        "height_cm": 165,
        "weight_kg": 55,
        "outfit_category": "party",
    }
    corrected = _consultation_arguments(
        "Actually 57 kg, and an everyday outfit please.",
        {"fashion_preferences": facts},
    )
    assert corrected == {**facts, "weight_kg": 57, "outfit_category": "everyday"}


@pytest.mark.parametrize(
    "utterance",
    [
        "I am 170 cm, sorry, actually 1.65 m and 60 kg, actually 55 kg.",
        "I am 1.70 m, actually 165 cm and 55 kg, not 60 kg.",
        "I am 165 cm, not 170 cm, and 55 kg.",
    ],
)
def test_spoken_measurement_corrections_use_latest_affirmative_value(utterance):
    facts = _consultation_arguments(
        utterance,
        {
            "fashion_preferences": {"outfit_category": "party", "age_group": "28"},
        },
    )
    assert facts["height_cm"] == 165
    assert facts["weight_kg"] == 55
    assert facts["age_group"] == "28"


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
