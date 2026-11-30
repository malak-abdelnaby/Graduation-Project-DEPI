"""Candidate profile: the minimal, non-sensitive information we keep about a candidate.

Deliberately absent: date of birth, gender, nationality, photo, address. Intervo doesn't
need them, and they must never influence scoring (docs/decisions/0008-scoring-contract.md).
"""

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

SENIORITY_LEVELS = ("intern", "junior", "mid", "senior", "lead")


class CandidateProfile(TimestampMixin, Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        CheckConstraint(
            "seniority IS NULL OR seniority IN ('intern','junior','mid','senior','lead')",
            name="seniority_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # unique=True makes this one-to-one: each user has exactly one profile.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    target_role: Mapped[str | None] = mapped_column(String(150))
    seniority: Mapped[str | None] = mapped_column(String(20))
    # UI and default interview language (en, ar, ar-EG). Never changed automatically.
    preferred_language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    # What the candidate *wants* (user-provided, separate from what the CV says):
    # target_roles, locations, remote_preference, employment_types, industries, interests,
    # salary expectations. Validated by app/careers/schemas.py.
    career_preferences: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
