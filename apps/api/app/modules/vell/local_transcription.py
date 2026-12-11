"""Bounded, CPU-only speech recognition. Audio stays in memory."""

import base64
import binascii
import io
import logging
import threading
import time

import av
import numpy as np

from app.core.config import settings
from app.core.errors import AppError
from app.modules.vell.occasion_intent import occasion_category

_gate = threading.Lock()
_model = None
logger = logging.getLogger("styleai.voice")


def load_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel(
            settings.vell_stt_model,
            device="cpu",
            compute_type="int8",
            cpu_threads=4,
            num_workers=1,
            download_root=settings.vell_stt_cache,
        )
    return _model


def transcription_prompt(preferences: dict | None) -> str | None:
    preferences = preferences or {}
    if preferences.get("outfit_category") not in (None, "all") and preferences.get(
        "model_presentation"
    ) not in ("MALE", "FEMALE"):
        # Supply vocabulary, not an instruction to choose an answer. Both
        # alternatives must be represented equally; silence stays silence.
        return "Fashion consultation. Gender: male or female. Male. Female."
    # Balanced vocabulary helps distinguish short occasion answers without
    # priming recognition toward the category from a previous consultation.
    return (
        "Fashion outfit consultation. Occasions: everyday, every day, casual; "
        "athletic, sporty, sports, gym; sleep, sleeping, pajamas; "
        "street, streetwear; party, birthday; formal, office, wedding."
    )


def transcribe(data: str, format: str, *, prompt: str | None = None) -> dict:
    started = time.monotonic()
    try:
        raw = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise AppError(422, "VOICE_AUDIO_INVALID", "Dữ liệu âm thanh không hợp lệ.") from exc
    signatures = {
        "webm": raw.startswith(b"\x1a\x45\xdf\xa3"),
        "m4a": raw[4:8] == b"ftyp",
        "wav": raw.startswith(b"RIFF") and raw[8:12] == b"WAVE",
    }
    if len(raw) < 16 or len(raw) > 1_500_000 or not signatures.get(format):
        raise AppError(422, "VOICE_AUDIO_INVALID", "Định dạng âm thanh không hợp lệ.")
    if not _gate.acquire(blocking=False):
        raise AppError(429, "VOICE_STT_BUSY", "Mira đang chép lời một lượt khác. Hãy thử lại sau.")
    try:
        try:
            model = load_model()
        except Exception as exc:
            raise AppError(
                503,
                "VOICE_STT_NOT_READY",
                "Model nhận dạng trên máy chủ chưa sẵn sàng. Hãy kiểm tra tải model Whisper.",
            ) from exc
        try:
            chunks = []
            samples = 0
            with av.open(io.BytesIO(raw)) as container:
                resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
                for frame in container.decode(audio=0):
                    for converted in resampler.resample(frame):
                        chunk = converted.to_ndarray().reshape(-1)
                        samples += chunk.size
                        if samples > 25 * 16000:
                            raise AppError(
                                422, "VOICE_AUDIO_TOO_LONG", "Hãy gửi đoạn ghi âm ngắn hơn 25 giây."
                            )
                        chunks.append(chunk)
                for converted in resampler.resample(None):
                    chunks.append(converted.to_ndarray().reshape(-1))
            audio = (
                np.concatenate(chunks).astype(np.float32) / 32768.0
                if chunks
                else np.empty(0, dtype=np.float32)
            )
        except AppError:
            raise
        except Exception as exc:
            raise AppError(422, "VOICE_AUDIO_INVALID", "Không đọc được đoạn ghi âm.") from exc
        if len(audio) > 25 * 16000:
            raise AppError(422, "VOICE_AUDIO_TOO_LONG", "Hãy gửi đoạn ghi âm ngắn hơn 25 giây.")
        if len(audio) < 1600:
            return {"text": ""}
        try:
            segments, _ = model.transcribe(
                audio,
                language="en",
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=False,
                initial_prompt=prompt,
                temperature=0,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:
            raise AppError(
                503, "VOICE_STT_FAILED", "Không chép lời được lượt nói. Hãy thử lại."
            ) from exc
        logger.info(
            "mira_stt duration_ms=%d chars=%d category=%s",
            round((time.monotonic() - started) * 1000),
            len(text),
            occasion_category(text) or "unknown",
        )
        return {"text": text}
    finally:
        _gate.release()
