"""The `job_targets` table: jobs a candidate wants to practise for."""

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class JobTarget(TimestampMixin, Base):
    __tablename__ = "job_targets"
    __table_args__ = (
        CheckConstraint("source IN ('pasted','predefined')", name="source_valid"),
        CheckConstraint(
            "(source = 'pasted' AND description IS NOT NULL) OR "
            "(source = 'predefined' AND role_key IS NOT NULL)",
            name="source_fields_present",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    role_key: Mapped[str | None] = mapped_column(String(50))
    # The pasted job description (null for predefined roles). Not personal data.
    description: Mapped[str | None] = mapped_column(Text)
    analysis: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    analysis_version: Mapped[str] = mapped_column(String(40), nullable=False)
