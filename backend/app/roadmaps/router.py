"""HTTP endpoints for the career roadmap: /api/roadmap."""

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.session import get_db
from app.roadmaps import service
from app.roadmaps.models import CareerRoadmap

router = APIRouter(prefix="/api/roadmap", tags=["roadmap"])
generate_limiter = SlidingWindowRateLimiter(max_attempts=20, window_seconds=3600)


class MilestoneOut(BaseModel):
    id: uuid.UUID
    position: int
    kind: str
    title: str
    description: str
    skill: str | None
    status: Literal["todo", "in_progress", "done", "skipped"]
    effort_hours: float | None
    depends_on: list[int]
    resources: list[dict[str, Any]]
    exercises: list[str]
    source: str
    completed_at: datetime | None


class RoadmapOut(BaseModel):
    id: uuid.UUID
    target_role: str
    role_key: str | None
    goal: str
    summary: str | None
    language: str
    readiness: dict[str, Any]
    gaps: list[dict[str, Any]]
    history: list[dict[str, Any]]
    generated_by: str
    created_at: datetime
    refreshed_at: datetime | None
    progress: dict[str, int]
    milestones: list[MilestoneOut]
    suggestions: list[dict[str, Any]]


class GenerateIn(BaseModel):
    target_role: str | None = Field(default=None, max_length=150)
    role_key: str | None = Field(default=None, max_length=50)


class MilestoneUpdate(BaseModel):
    status: Literal["todo", "in_progress", "done", "skipped"]


def _out(db: Session, user: User, r: CareerRoadmap) -> RoadmapOut:
    done = sum(1 for m in r.milestones if m.status == "done")
    return RoadmapOut(
        id=r.id,
        target_role=r.target_role,
        role_key=r.role_key,
        goal=r.goal,
        summary=r.summary,
        language=r.language,
        readiness=r.readiness,
        gaps=r.gaps,
        history=r.history,
        generated_by=r.generated_by,
        created_at=r.created_at,
        refreshed_at=r.refreshed_at,
        progress={
            "done": done,
            "total": len(r.milestones),
            "percent": round(100 * done / len(r.milestones)) if r.milestones else 0,
        },
        milestones=[MilestoneOut.model_validate(m, from_attributes=True) for m in r.milestones],
        suggestions=service.suggestions(db, user, r),
    )


@router.get("", response_model=RoadmapOut)
def get_roadmap(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RoadmapOut:
    return _out(db, user, service.require_active(db, user))


@router.post("", response_model=RoadmapOut)
def generate(
    body: GenerateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RoadmapOut:
    """Create a new roadmap for a target role (the previous one is archived, not deleted)."""
    if not generate_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_roadmaps", "Too many roadmaps generated. Try again later.")
    return _out(db, user, service.generate(db, user, body.target_role, body.role_key))


@router.post("/refresh", response_model=RoadmapOut)
def refresh(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> RoadmapOut:
    """Recompute readiness and gaps from your latest profile and interviews; progress is kept."""
    return _out(db, user, service.refresh(db, user))


@router.patch("/milestones/{milestone_id}", response_model=RoadmapOut)
def update_milestone(
    milestone_id: uuid.UUID,
    body: MilestoneUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RoadmapOut:
    return _out(db, user, service.update_milestone(db, user, milestone_id, body.status))
