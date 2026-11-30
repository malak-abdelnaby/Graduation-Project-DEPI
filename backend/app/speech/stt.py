"""Speech-to-text behind a small interface (ADR-0010).

`FasterWhisperSTT` runs the open Whisper weights through CTranslate2 (faster-whisper, MIT).
Untrusted audio is *decoded in a sandboxed child process* (memory cap + time limit, like CV
parsing), and only the resulting PCM samples reach the model in this process. Audio is
never written to disk here.
"""

import io
import logging
import multiprocessing
import threading
from dataclasses import dataclass, field
from multiprocessing.connection import Connection
from typing import Any, Protocol

import numpy as np

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000
DECODE_TIMEOUT_SECONDS = 20
DECODE_MEMORY_LIMIT_BYTES = 768 * 1024 * 1024  # headroom above what the child inherits

# Prompts nudge Whisper to keep English technical terms in Latin script inside Arabic
# speech, and to transcribe hesitation sounds instead of silently removing them.
INITIAL_PROMPTS = {
    "en": "Umm, so, let me think... I used Python, SQL, REST APIs and Docker in my last role.",
    "ar": "اممم، يعني، أنا اشتغلت على Python و SQL و API و Docker في الشغل اللي فات.",
}


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class Transcript:
    text: str
    language: str | None
    language_probability: float | None
    duration: float
    segments: list[Segment] = field(default_factory=list)
    model: str = ""


class SpeechToText(Protocol):
    name: str

    def available(self) -> bool: ...

    def transcribe(self, audio: bytes, language: str | None) -> Transcript: ...


# ---------- sandboxed decoding ----------

_context = multiprocessing.get_context("forkserver")


def _current_address_space() -> int:
    """Virtual memory currently mapped by this process (Linux), in bytes."""
    try:
        with open("/proc/self/statm") as f:
            pages = int(f.read().split()[0])
        import resource

        return pages * resource.getpagesize()
    except (OSError, ValueError):
        return 0


def _decode_child(data: bytes, conn: Connection, max_seconds: int) -> None:
    """Decode to 16 kHz mono float32 with PyAV only (importing the whole speech stack would
    not fit in the child's memory cap: BLAS thread pools reserve a lot of address space)."""
    try:
        import os
        import resource

        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        # The forked child already maps what the parent loaded (NumPy, PyTorch...), so the
        # cap is "what is mapped now + headroom" rather than an absolute number.
        limit = _current_address_space() + DECODE_MEMORY_LIMIT_BYTES
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        import av

        container = av.open(io.BytesIO(data), mode="r")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        chunks: list[np.ndarray] = []
        total = 0
        limit = (max_seconds + 1) * SAMPLE_RATE  # stop early: a long file can't exhaust memory
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunk = out.to_ndarray().reshape(-1)
                chunks.append(chunk)
                total += chunk.size
            if total > limit:
                break
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
        container.close()
        samples = np.concatenate(chunks).astype(np.float32) / 32768.0 if chunks else np.zeros(0)
        conn.send(("ok", samples.astype(np.float32).tobytes()))
    except Exception:  # noqa: BLE001 - any decoder failure means "unreadable audio"
        conn.send(("error", "decode"))
    finally:
        conn.close()


def decode_in_sandbox(data: bytes) -> np.ndarray:
    parent, child = _context.Pipe(duplex=False)
    max_seconds = get_settings().stt_max_seconds
    process = _context.Process(target=_decode_child, args=(data, child, max_seconds), daemon=True)
    process.start()
    child.close()
    try:
        if not parent.poll(DECODE_TIMEOUT_SECONDS):
            raise AppError(422, "audio_unreadable", "The recording took too long to process.")
        try:
            status, payload = parent.recv()
        except EOFError:
            raise AppError(422, "audio_unreadable", "We couldn't read this recording.") from None
    finally:
        if process.is_alive():
            process.kill()
        process.join(timeout=2)
        parent.close()
    if status != "ok":
        raise AppError(422, "audio_unreadable", "We couldn't read this recording.")
    return np.frombuffer(payload, dtype=np.float32)


# ---------- faster-whisper ----------


class FasterWhisperSTT:
    def __init__(self) -> None:
        settings = get_settings()
        self.model_name = settings.stt_model
        self.name = f"faster-whisper:{self.model_name}"
        self._settings = settings
        self._model: Any = None
        self._lock = threading.Lock()
        self._load_error: str | None = None

    def available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False
        return self._load_error is None

    def _get_model(self) -> Any:
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                try:
                    self._model = WhisperModel(
                        self.model_name,
                        device=self._settings.stt_device,
                        compute_type=self._settings.stt_compute_type,
                        download_root=self._settings.stt_model_dir,
                        local_files_only=self._settings.stt_model_dir is not None,
                    )
                except Exception as exc:
                    self._load_error = type(exc).__name__
                    logger.error(
                        "stt model failed to load", extra={"fields": {"error": self._load_error}}
                    )
                    raise AppError(
                        503, "stt_unavailable", "Speech recognition isn't available."
                    ) from exc
            return self._model

    def warm_up(self) -> None:
        try:
            self._get_model()
        except AppError:
            pass

    def transcribe(self, audio: bytes, language: str | None) -> Transcript:
        samples = decode_in_sandbox(audio)
        duration = len(samples) / SAMPLE_RATE
        if duration < 0.3:
            raise AppError(422, "audio_too_short", "The recording is too short. Please try again.")
        if duration > self._settings.stt_max_seconds:
            raise AppError(
                413,
                "audio_too_long",
                f"Recordings can be at most {self._settings.stt_max_seconds // 60} minutes.",
            )
        model = self._get_model()
        segments_iter, info = model.transcribe(
            samples,
            language=language,
            initial_prompt=INITIAL_PROMPTS.get(language or "", None),
            vad_filter=True,
            beam_size=5,
            condition_on_previous_text=False,
        )
        segments = [Segment(start=s.start, end=s.end, text=s.text.strip()) for s in segments_iter]
        return Transcript(
            text=" ".join(s.text for s in segments if s.text).strip(),
            language=info.language,
            language_probability=round(float(info.language_probability), 3),
            duration=round(duration, 2),
            segments=segments,
            model=self.name,
        )


class UnavailableSTT:
    name = "none"

    def available(self) -> bool:
        return False

    def transcribe(self, audio: bytes, language: str | None) -> Transcript:
        raise AppError(503, "stt_unavailable", "Speech recognition isn't enabled on this server.")


_stt: SpeechToText | None = None


def get_stt() -> SpeechToText:
    global _stt
    if _stt is None:
        _stt = (
            FasterWhisperSTT()
            if get_settings().stt_provider == "faster_whisper"
            else UnavailableSTT()
        )
    return _stt


def set_stt(stt: SpeechToText | None) -> None:
    """Replace the engine (tests use a fake)."""
    global _stt
    _stt = stt
