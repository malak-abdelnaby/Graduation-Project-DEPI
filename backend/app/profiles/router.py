"""HTTP endpoints for the candidate profile: /api/profile."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.db.session import get_db
from app.profiles.models import CandidateProfile

router = APIRouter(prefix="/api/profile", tags=["profile"])

Seniority = Literal["intern", "junior", "mid", "senior", "lead"]


class ProfileOut(BaseModel):
    display_name: str
    target_role: str | None
    seniority: Seniority | None
    preferred_language: str = "en"


class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    target_role: str | None = Field(default=None, max_length=150)
    seniority: Seniority | None = None


def _get_profile(db: Session, user: User) -> CandidateProfile:
    # Always filter by the logged-in user's id: users can only ever see their own profile.
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    if profile is None:
        raise AppError(404, "profile_not_found", "Profile not found.")
    return profile


def _out(profile: CandidateProfile) -> ProfileOut:
    return ProfileOut.model_validate(profile, from_attributes=True)


@router.get("", response_model=ProfileOut)
def get_profile(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    return _out(_get_profile(db, user))


@router.put("", response_model=ProfileOut)
def update_profile(
    body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    profile = _get_profile(db, user)
    profile.display_name = body.display_name.strip()
    profile.target_role = body.target_role.strip() if body.target_role else None
    profile.seniority = body.seniority
    db.commit()
    return _out(profile)
