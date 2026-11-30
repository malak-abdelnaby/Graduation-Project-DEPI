"""HTTP endpoints for speech: /api/speech (transcription and optional server TTS)."""

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.speech import service

router = APIRouter(prefix="/api/speech", tags=["speech"])

transcribe_limiter = SlidingWindowRateLimiter(max_attempts=120, window_seconds=3600)
tts_limiter = SlidingWindowRateLimiter(max_attempts=300, window_seconds=3600)


@router.get("/capabilities")
def capabilities(_: User = Depends(get_current_user)) -> dict:
    return service.speech_capabilities()


@router.post("/transcribe")
def transcribe(
    audio: UploadFile = File(..., description="webm/ogg/wav/mp4/mp3 recording, at most 12 MB"),
    language: str | None = Form(default=None, pattern=r"^(en|ar|ar-EG)$"),
    user: User = Depends(get_current_user),
) -> dict:
    """Transcribe one spoken turn. The audio is decoded in memory and discarded afterwards."""
    if not transcribe_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_transcriptions", "Too many recordings. Please wait a little.")
    data = audio.file.read(service.MAX_AUDIO_BYTES + 1)
    return service.transcribe(data, language)


class SynthesizeIn(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    language: str = Field(default="en", pattern=r"^(en|ar|ar-EG)$")


@router.post("/synthesize")
def synthesize(body: SynthesizeIn, user: User = Depends(get_current_user)) -> Response:
    if not tts_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_requests", "Too many requests. Please wait a little.")
    return Response(content=service.synthesize(body.text, body.language), media_type="audio/wav")
