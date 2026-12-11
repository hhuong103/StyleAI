import base64
import io
import wave
from types import SimpleNamespace

import pytest

from app.core.errors import AppError
from app.modules.vell import local_transcription as stt


def wav(seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(32000 * seconds))
    return base64.b64encode(out.getvalue()).decode()


@pytest.mark.parametrize("data", ["invalid", base64.b64encode(b"bad audio" * 3).decode()])
def test_invalid_audio_rejected(data):
    with pytest.raises(AppError) as error:
        stt.transcribe(data, "wav")
    assert error.value.code == "VOICE_AUDIO_INVALID"


def test_decode_inference_and_silence(monkeypatch):
    class Model:
        def transcribe(self, audio, **options):
            assert len(audio) == 16000
            assert options["vad_filter"] is True
            return iter([SimpleNamespace(text=" Hello Mira. ")]), None

    monkeypatch.setattr(stt, "_model", Model())
    assert stt.transcribe(wav(), "wav") == {"text": "Hello Mira."}


def test_duration_bounded(monkeypatch):
    monkeypatch.setattr(stt, "_model", object())
    with pytest.raises(AppError) as error:
        stt.transcribe(wav(26), "wav")
    assert error.value.code == "VOICE_AUDIO_TOO_LONG"


def test_busy_does_not_queue_unbounded_work():
    with stt._gate:
        with pytest.raises(AppError) as error:
            stt.transcribe(wav(), "wav")
    assert error.value.code == "VOICE_STT_BUSY"


def test_full_transcript_keeps_non_fashion_sentences_and_long_output(monkeypatch):
    text = (
        "Hello, I had a long day. I am talking about something unrelated. " * 60
    ) + "I need an outfit for a small party."

    class Model:
        def transcribe(self, *args, **kwargs):
            return iter([SimpleNamespace(text=text)]), None

    monkeypatch.setattr(stt, "_model", Model())
    assert stt.transcribe(wav(), "wav")["text"] == text


def test_model_failure_releases_gate(monkeypatch):
    def unavailable():
        raise RuntimeError("private download error")

    monkeypatch.setattr(stt, "load_model", unavailable)
    with pytest.raises(AppError) as error:
        stt.transcribe(wav(), "wav")
    assert error.value.code == "VOICE_STT_NOT_READY"
    assert "private" not in error.value.message
    assert stt._gate.acquire(blocking=False)
    stt._gate.release()
