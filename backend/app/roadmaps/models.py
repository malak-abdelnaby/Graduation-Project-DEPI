"""Tables for personalised career roadmaps.

    career_roadmaps 1 ──< roadmap_milestones

A user has at most one *active* roadmap (partial unique index); regenerating archives the
old one, so history is kept. Milestones carry their own status, so progress survives an
adaptive refresh (completed milestones are never removed by a refresh).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

MILESTONE_KINDS = ("learn", "practice", "project", "interview", "reassess")
MILESTONE_STATUSES = ("todo", "in_progress", "done", "skipped")


class CareerRoadmap(TimestampMixin, Base):
    __tablename__ = "career_roadmaps"
    __table_args__ = (
        CheckConstraint("status IN ('active','archived')", name="status_valid"),
        Index(
            "uq_career_roadmaps_one_active",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    target_role: Mapped[str] = mapped_column(String(200), nullable=False)
    role_key: Mapped[str | None] = mapped_column(String(50))
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    # {score 0-100, level, components{...}} computed by fixed rules (roadmaps/readiness.py)
    readiness: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # [{skill, importance, source, evidence}] — why each gap is on the roadmap
    gaps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    # Readiness history: [{date, score}] appended on every refresh
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    generated_by: Mapped[str] = mapped_column(String(80), nullable=False)
    refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    milestones: Mapped[list["RoadmapMilestone"]] = relationship(
        back_populates="roadmap",
        order_by="RoadmapMilestone.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class RoadmapMilestone(TimestampMixin, Base):
    __tablename__ = "roadmap_milestones"
    __table_args__ = (
        UniqueConstraint("roadmap_id", "position", name="uq_roadmap_milestones_position"),
        CheckConstraint(
            "kind IN ('learn','practice','project','interview','reassess')", name="kind_valid"
        ),
        CheckConstraint("status IN ('todo','in_progress','done','skipped')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    roadmap_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("career_roadmaps.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    skill: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="todo")
    effort_hours: Mapped[float | None] = mapped_column(Float)
    depends_on: Mapped[list[int]] = mapped_column(JSONB, nullable=False, default=list)
    # Only from the curated catalogue (app/learning/data/resources.yaml): no invented links.
    resources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    exercises: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="catalog")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    roadmap: Mapped[CareerRoadmap] = relationship(back_populates="milestones")
