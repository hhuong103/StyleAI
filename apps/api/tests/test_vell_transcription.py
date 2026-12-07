"""Exercise audio decoding and the decoder contract without downloading a model."""

import base64
import io
import wave
from types import SimpleNamespace

import pytest

from app.modules.vell import local_transcription


def test_occasion_prompt_is_balanced_and_does_not_reinforce_previous_formal():
    initial = local_transcription.transcription_prompt({})
    saved = local_transcription.transcription_prompt(
        {
            "outfit_category": "formal",
            "model_presentation": "MALE",
        }
    )
    assert initial == saved
    for keyword in ["everyday", "every day", "athletic", "sleep", "street", "party", "formal"]:
        assert keyword in initial


@pytest.mark.parametrize("transcript", ["Male.", "Female.", ""])
def test_contextual_decoder_preserves_recognized_answer_and_silence(monkeypatch, transcript):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\0\0" * 16000)
    prompt = local_transcription.transcription_prompt({"outfit_category": "sleep"})

    def decode(audio, **options):
        assert len(audio) == 16000
        assert options["initial_prompt"] == prompt
        assert options["beam_size"] == 5
        assert options["temperature"] == 0
        assert options["vad_filter"] is True
        assert options["condition_on_previous_text"] is False
        return iter([SimpleNamespace(text=transcript)] if transcript else []), None

    monkeypatch.setattr(
        local_transcription, "load_model", lambda: SimpleNamespace(transcribe=decode)
    )
    result = local_transcription.transcribe(
        base64.b64encode(buffer.getvalue()).decode(),
        "wav",
        prompt=prompt,
    )
    assert result == {"text": transcript}
