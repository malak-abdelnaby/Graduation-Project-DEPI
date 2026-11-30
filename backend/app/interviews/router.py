"""HTTP endpoints for mock interviews: /api/interviews."""

import re
import uuid

from fastapi import APIRouter, Depends, File, Form, Header, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.session import get_db
from app.interviews import service
from app.interviews.schemas import AnswerCreate, InterviewCreate, InterviewOut, InterviewSummary
from app.speech import service as speech
from app.speech.router import transcribe_limiter

router = APIRouter(prefix="/api/interviews", tags=["interviews"])

create_limiter = SlidingWindowRateLimiter(max_attempts=30, window_seconds=3600)
answer_limiter = SlidingWindowRateLimiter(max_attempts=120, window_seconds=3600)
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


@router.get("", response_model=list[InterviewSummary])
def list_interviews(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[InterviewSummary]:
    return service.list_interviews(db, user)


@router.post("", response_model=InterviewOut, status_code=status.HTTP_201_CREATED)
def create_interview(
    body: InterviewCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InterviewOut:
    """Save an interview configuration as a draft. Call /start to begin."""
    if not create_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_interviews", "Too many interviews started. Try later.")
    return service.to_out(service.create_interview(db, user, body))


@router.get("/{interview_id}", response_model=InterviewOut)
def get_interview(
    interview_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InterviewOut:
    """Current state: answered questions and the current one. Used to resume after a refresh."""
    return service.get_interview(db, user, interview_id)


@router.post("/{interview_id}/start", response_model=InterviewOut)
def start_interview(
    interview_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InterviewOut:
    """Select the questions and move the interview from draft to in progress."""
    return service.start_interview(db, user, interview_id)


@router.post(
    "/{interview_id}/answers", response_model=InterviewOut, status_code=status.HTTP_201_CREATED
)
def submit_answer(
    interview_id: uuid.UUID,
    body: AnswerCreate,
    response: Response,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        description="A unique value per answer attempt (e.g. a UUID). Retries reuse it.",
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InterviewOut:
    """Answer the current question. Retrying with the same Idempotency-Key is safe (200)."""
    if not _IDEMPOTENCY_KEY.match(idempotency_key):
        raise AppError(422, "invalid_idempotency_key", "Idempotency-Key must be 8-64 characters.")
    if not answer_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_answers", "Too many answers submitted. Try later.")
    interview, created = service.submit_answer(db, user, interview_id, body, idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return interview


@router.post("/{interview_id}/transcribe")
def transcribe_answer(
    interview_id: uuid.UUID,
    question_id: uuid.UUID = Form(...),
    audio: UploadFile = File(..., description="the spoken answer to the current question"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Transcribe a spoken answer in the interview's language and keep its audio observations
    (pace, fillers, pauses) for the answer that follows. The audio itself is discarded."""
    if not transcribe_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_transcriptions", "Too many recordings. Please wait a little.")
    session = service.load_session(db, user, interview_id)
    data = audio.file.read(speech.MAX_AUDIO_BYTES + 1)
    db.rollback()  # don't hold a transaction open while the speech model runs
    result = speech.transcribe(data, session.language)
    service.store_transcription(db, user, interview_id, question_id, result["audio_metrics"])
    return result


@router.post("/{interview_id}/finish", response_model=InterviewOut)
def finish_interview(
    interview_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InterviewOut:
    """End the interview now. Answered questions are evaluated and reported."""
    return service.finish_interview(db, user, interview_id)


@router.post("/{interview_id}/abandon", response_model=InterviewOut)
def abandon_interview(
    interview_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InterviewOut:
    return service.abandon_interview(db, user, interview_id)
