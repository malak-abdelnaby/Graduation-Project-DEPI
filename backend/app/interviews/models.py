"""Tables for mock interviews: sessions, their questions, and the candidate's answers.

    interview_sessions 1 ──< session_questions 1 ──o answers

A session stores *snapshots* of the CV data and job analysis it was built from, and each
question stores a copy of its text, rubric and reference answer. So a report from months
ago still makes sense even after the CV is replaced or the question bank is edited.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

SESSION_STATUSES = ("draft", "in_progress", "completed", "abandoned")
INTERVIEW_TYPES = ("technical", "behavioral", "hr", "mixed")
MODES = ("text", "voice")
DIFFICULTIES = ("easy", "medium", "hard", "adaptive")


class InterviewSession(Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','in_progress','completed','abandoned')", name="status_valid"
        ),
        CheckConstraint(
            "interview_type IN ('technical','behavioral','hr','mixed')", name="interview_type_valid"
        ),
        CheckConstraint("mode IN ('text','voice')", name="mode_valid"),
        CheckConstraint(
            "difficulty IN ('easy','medium','hard','adaptive')", name="difficulty_valid"
        ),
        CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes BETWEEN 5 AND 90",
            name="duration_range",
        ),
        CheckConstraint("num_questions BETWEEN 3 AND 10", name="num_questions_range"),
        Index("ix_interview_sessions_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # SET NULL: deleting a job target or CV keeps the session (it has its own snapshots).
    job_target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("job_targets.id", ondelete="SET NULL")
    )
    cv_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cv_documents.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    interview_type: Mapped[str] = mapped_column(String(20), nullable=False)
    num_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    seniority: Mapped[str | None] = mapped_column(String(20))
    job_title: Mapped[str] = mapped_column(String(200), nullable=False)
    job_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    cv_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    bank_version: Mapped[str | None] = mapped_column(String(40))
    # Platform v2: how the interview is conducted.
    mode: Mapped[str] = mapped_column(
        String(10), nullable=False, default="text", server_default="text"
    )
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    difficulty: Mapped[str] = mapped_column(
        String(20), nullable=False, default="adaptive", server_default="adaptive"
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    # What the interviewer said outside questions: introduction, closing (list of turns).
    conversation: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    # Conversation-engine state: performance estimate, difficulty level, end reason, ...
    engine_state: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    questions: Mapped[list["SessionQuestion"]] = relationship(
        back_populates="session",
        order_by="SessionQuestion.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class SessionQuestion(Base):
    __tablename__ = "session_questions"
    __table_args__ = (
        UniqueConstraint("session_id", "position", name="uq_session_questions_position"),
        CheckConstraint("kind IN ('main','follow_up')", name="kind_valid"),
        CheckConstraint(
            "source IN ('bank','template','follow_up','ai_follow_up')", name="source_valid"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-based order shown
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session_questions.id", ondelete="CASCADE")
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    bank_question_id: Mapped[str | None] = mapped_column(String(40))
    question_type: Mapped[str] = mapped_column(String(30), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    competencies: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    skills: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    rubric_points: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    reference_answer: Mapped[str | None] = mapped_column(Text)
    selection_reason: Mapped[str] = mapped_column(Text, nullable=False)
    # The original English text when `text` was translated into the interview language.
    text_en: Mapped[str | None] = mapped_column(Text)
    # What the interviewer says before asking (acknowledgement + transition).
    preface: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[InterviewSession] = relationship(back_populates="questions")
    answer: Mapped["Answer | None"] = relationship(
        back_populates="question", cascade="all, delete-orphan", passive_deletes=True
    )


class Answer(Base):
    __tablename__ = "answers"
    __table_args__ = (
        CheckConstraint(
            "evaluation_status IN ('pending','completed','failed')",
            name="evaluation_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # unique: one answer per question. This is what makes double submission impossible.
    session_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session_questions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Sent by the client; a retry with the same key returns the stored answer.
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # pending -> completed (evaluation stored) or failed (answer kept, can be retried).
    evaluation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    # Platform v2: typed or spoken, and what speech analysis measured (no audio is stored).
    input_mode: Mapped[str] = mapped_column(
        String(10), nullable=False, default="text", server_default="text"
    )
    language_detected: Mapped[str | None] = mapped_column(String(10))
    audio_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    question: Mapped[SessionQuestion] = relationship(back_populates="answer")
