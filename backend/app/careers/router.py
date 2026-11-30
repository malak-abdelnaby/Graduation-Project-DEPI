"""HTTP endpoints for the career profile: /api/career."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.careers import service
from app.careers.schemas import CareerPreferences, CareerProfileOut, LanguageUpdate
from app.db.session import get_db
from app.llm.provider import get_llm_provider
from app.speech.service import speech_capabilities

router = APIRouter(prefix="/api/career", tags=["career"])


@router.get("/profile", response_model=CareerProfileOut)
def get_profile(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> CareerProfileOut:
    """CV facts (reviewed), stated preferences, and how complete the profile is."""
    return service.get_career_profile(db, user)


@router.put("/preferences", response_model=CareerProfileOut)
def put_preferences(
    body: CareerPreferences, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> CareerProfileOut:
    return service.update_preferences(db, user, body)


@router.put("/language", status_code=status.HTTP_204_NO_CONTENT)
def put_language(
    body: LanguageUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """The user's preferred language (UI and default for interviews and the assistant)."""
    service.update_language(db, user, body.preferred_language)


capabilities_router = APIRouter(prefix="/api/capabilities", tags=["career"])


@capabilities_router.get("")
def get_capabilities(_: User = Depends(get_current_user)) -> dict:
    """Which optional engines are available, so the UI can label features honestly."""
    provider = get_llm_provider()
    return {
        "ai": {
            "provider": provider.name,
            "generative": bool(getattr(provider, "generative", False)),
        },
        "speech": speech_capabilities(),
        "languages": ["en", "ar", "ar-EG"],
    }
