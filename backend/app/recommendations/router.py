"""HTTP endpoints: /api/recommendations (job matches) and /api/applications (tracking)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.session import get_db
from app.recommendations import service
from app.recommendations.schemas import (
    ApplicationCreate,
    ApplicationOut,
    ApplicationsOut,
    ApplicationStatus,
    ApplicationUpdate,
    ListingDetailOut,
    PrepareOut,
    ProviderStatus,
    RecommendationsOut,
)

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])
applications_router = APIRouter(prefix="/api/applications", tags=["applications"])

refresh_limiter = SlidingWindowRateLimiter(max_attempts=6, window_seconds=3600)


@router.get("", response_model=RecommendationsOut)
def get_recommendations(
    page: int = Query(1, ge=1, le=500),
    page_size: int = Query(20, ge=5, le=100),
    sort: Literal["match", "date"] = "match",
    min_score: int = Query(service.DEFAULT_MIN_SCORE, ge=0, le=100),
    remote: Literal["remote", "hybrid", "onsite"] | None = None,
    location: str | None = Query(None, max_length=80),
    employment_type: Literal["full_time", "part_time", "contract", "internship"] | None = None,
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] | None = None,
    posted_within_days: int | None = Query(None, ge=1, le=120),
    company: str | None = Query(None, max_length=80),
    skill: str | None = Query(None, max_length=60),
    min_salary: int | None = Query(None, ge=0, le=10_000_000),
    provider: str | None = Query(None, max_length=30),
    q: str | None = Query(None, max_length=80),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecommendationsOut:
    """Ranked openings from every enabled source, with an explainable match for each.
    Starts a background refresh when the cached results for your profile are stale."""
    filters = {
        "remote": remote,
        "location": location,
        "employment_type": employment_type,
        "seniority": seniority,
        "posted_within_days": posted_within_days,
        "company": company,
        "skill": skill,
        "min_salary": min_salary,
        "provider": provider,
        "q": q,
    }
    return service.recommendations(db, user, filters, page, page_size, sort, min_score)


@router.post("/refresh", status_code=status.HTTP_202_ACCEPTED)
def refresh(user: User = Depends(get_current_user)) -> dict:
    if not refresh_limiter.hit(str(user.id)):
        raise AppError(
            429, "too_many_refreshes", "Job sources were refreshed recently. Try again later."
        )
    return {"started": service.schedule_refresh(user, force=True)}


@router.get("/providers", response_model=list[ProviderStatus])
def providers(
    _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ProviderStatus]:
    """Which job sources are enabled, when they were last fetched, and their listing counts."""
    return service.provider_statuses(db)


@router.get("/{listing_id}", response_model=ListingDetailOut)
def get_listing(
    listing_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ListingDetailOut:
    return service.listing_detail(db, user, listing_id)


@applications_router.get("", response_model=ApplicationsOut)
def list_applications(
    status_filter: ApplicationStatus | None = Query(None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationsOut:
    return service.list_applications(db, user, status_filter)


@applications_router.post("", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def create_application(
    body: ApplicationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ApplicationOut:
    """Track an opening (saved by default). Tracking the same opening again updates it."""
    return service.create_application(db, user, body)


@applications_router.patch("/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: uuid.UUID,
    body: ApplicationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    return service.update_application(db, user, app_id, body)


@applications_router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    app_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    service.delete_application(db, user, app_id)


@applications_router.post("/{app_id}/prepare", response_model=PrepareOut)
def prepare(
    app_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> PrepareOut:
    """Create a practice target from this opening, so you can start a tailored mock interview."""
    return PrepareOut(job_id=service.prepare_interview(db, user, app_id))
