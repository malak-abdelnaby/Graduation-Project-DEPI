"""Stored evaluation results: one per answer, plus one report per completed interview.

Each scoring layer is stored in its own column (docs/decisions/0008-scoring-contract.md),
so a reader can always tell a measured number from a model prediction or generated text:

    metrics   layer 1  deterministic rules (word count, rubric keyword coverage, evidence)
    nlp       layer 2  language analysis (semantic similarity, skills mentioned)
    ml        layer 3  supervised model prediction, or the labelled heuristic fallback
    feedback  layer 4  generated explanations (mock provider for now)

Versions are stored with every row, so an old report can always be interpreted, and
reports made with different methods are never silently compared.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    answer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("answers.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    methodology_version: Mapped[str] = mapped_column(String(40), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    nlp: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Null when the layer doesn't apply (no reference answer to compare with).
    ml: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Null if the feedback provider failed; the measured layers are still kept.
    feedback: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    feedback_error: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(80))
    llm_provider: Mapped[str] = mapped_column(String(40), nullable=False)
    # Layer 5 (ADR-0012): rubric scores with verified evidence, only from a real model.
    ai_assessment: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ai_provider: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SessionReport(Base):
    __tablename__ = "session_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    methodology_version: Mapped[str] = mapped_column(String(40), nullable=False)
    # The whole report as shown to the user (ReportContent as JSON), frozen at creation.
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
