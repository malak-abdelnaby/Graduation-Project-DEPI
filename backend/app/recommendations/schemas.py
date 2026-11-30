"""Request and response shapes for recommendations and application tracking."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "recommended", "saved", "applied", "interviewing", "rejected", "offer", "archived"
]


class Salary(BaseModel):
    min: float | None
    max: float | None
    currency: str | None
    period: str | None


class MatchOut(BaseModel):
    score: int  # 0-100, rounded to 5 (see ranking.py for the formula)
    band: Literal["strong", "good", "fair", "low"]
    relevant: bool
    components: dict[str, float]
    matching_skills: list[str]
    missing_skills: list[str]
    concerns: list[str]  # stable codes the UI translates
    cv_suggestions: list[dict[str, Any]]
    interview_prep: list[dict[str, Any]]


class ApplicationRef(BaseModel):
    id: uuid.UUID
    status: ApplicationStatus


class ListingOut(BaseModel):
    id: uuid.UUID
    title: str
    company: str
    location: str
    remote_type: str
    employment_type: str | None
    seniority: str | None
    description_excerpt: str
    required_skills: list[str]
    preferred_skills: list[str]
    salary: Salary | None
    posted_at: datetime | None
    url: str
    apply_url: str | None
    source_name: str
    provider: str
    also_on: list[str]
    match: MatchOut
    application: ApplicationRef | None


class ListingDetailOut(ListingOut):
    description: str
    min_years: int | None


class ProviderStatus(BaseModel):
    key: str
    source_name: str
    enabled: bool
    last_fetched_at: datetime | None
    last_status: str | None
    listings: int


class RecommendationsOut(BaseModel):
    items: list[ListingOut]
    total: int
    page: int
    page_size: int
    refreshing: bool
    needs_profile: bool
    queries: list[str]
    facets: dict[str, dict[str, int]]


class ApplicationCreate(BaseModel):
    listing_id: uuid.UUID
    status: ApplicationStatus = "saved"
    notes: str | None = Field(default=None, max_length=5000)


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    notes: str | None = Field(default=None, max_length=5000)


class ApplicationOut(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID | None
    job_target_id: uuid.UUID | None
    status: ApplicationStatus
    notes: str | None
    snapshot: dict[str, Any]
    match: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    status_changed_at: datetime
    applied_at: datetime | None


class ApplicationsOut(BaseModel):
    items: list[ApplicationOut]
    counts: dict[str, int]


class PrepareOut(BaseModel):
    job_id: uuid.UUID
