"""Speech services: capabilities, transcription with audio checks, optional server TTS."""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.errors import AppError
from app.llm.languages import get_language
from app.speech.metrics import compute_audio_metrics
from app.speech.stt import get_stt

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 12 * 1024 * 1024


def detect_audio_type(data: bytes) -> str:
    """Identify the container from its first bytes. Never trust the client's MIME type."""
    if len(data) < 12:
        raise AppError(422, "audio_unreadable", "The recording is empty.")
    if len(data) > MAX_AUDIO_BYTES:
        raise AppError(413, "audio_too_large", "The recording is too large.")
    head = data[:12]
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "wav"
    if head[4:8] == b"ftyp":
        return "mp4"
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "mp3"
    raise AppError(415, "unsupported_audio", "Unsupported audio format.")


def transcribe(data: bytes, language: str | None) -> dict[str, Any]:
    detect_audio_type(data)
    stt = get_stt()
    if not stt.available():
        raise AppError(503, "stt_unavailable", "Speech recognition isn't available on this server.")
    lang = get_language(language) if language else None
    result = stt.transcribe(data, lang.stt_code if lang else None)
    metrics = compute_audio_metrics(result.text, result.segments, result.duration, result.language)
    return {
        "text": result.text,
        "language": result.language,
        "language_probability": result.language_probability,
        "duration_seconds": result.duration,
        "model": result.model,
        "audio_metrics": metrics,
    }


def _piper_voice(language: str) -> Path | None:
    settings = get_settings()
    voices = settings.piper_voice_map
    voice = voices.get(language) or voices.get(language.split("-")[0])
    if not voice:
        return None
    path = Path(settings.piper_voices_dir) / f"{voice}.onnx"
    return path if path.is_file() else None


def speech_capabilities() -> dict[str, Any]:
    settings = get_settings()
    stt = get_stt()
    server_tts: list[str] = []
    if settings.tts_provider == "piper" and shutil.which(settings.piper_binary):
        server_tts = [code for code in ("en", "ar", "ar-EG") if _piper_voice(code)]
    return {
        "stt": {
            "available": stt.available(),
            "engine": stt.name,
            "max_seconds": settings.stt_max_seconds,
        },
        "tts": {"provider": "piper" if server_tts else "browser", "server_languages": server_tts},
        "audio_stored": False,  # audio is decoded in memory and discarded after transcription
    }


def synthesize(text: str, language: str) -> bytes:
    """Speak `text` with Piper (a separately installed binary, run as a subprocess)."""
    settings = get_settings()
    binary = shutil.which(settings.piper_binary) if settings.tts_provider == "piper" else None
    voice = _piper_voice(language)
    if not binary or not voice:
        raise AppError(
            501, "tts_not_available", "Server speech isn't configured; the browser voice is used."
        )
    try:
        completed = subprocess.run(  # noqa: S603 - fixed binary, no shell, text via stdin
            [binary, "--model", str(voice), "--output_file", "-"],
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=30,
            check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("piper failed", extra={"fields": {"error": type(exc).__name__}})
        raise AppError(502, "tts_failed", "Speech synthesis failed.") from exc
    return completed.stdout
