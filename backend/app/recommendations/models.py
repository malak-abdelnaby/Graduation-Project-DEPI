"""Tables for job recommendations (ADR-0013).

    job_listings        normalised openings fetched from public job APIs (shared cache)
    job_fetch_log       when each provider/query was last fetched (caching + rate limits)
    job_applications    a user's tracked opportunities (saved, applied, interviewing, ...)

Listings are public job postings, not personal data, so they are shared between users.
Everything a user does with a listing lives in job_applications, filtered by user_id.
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
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

REMOTE_TYPES = ("remote", "hybrid", "onsite", "unknown")
APPLICATION_STATUSES = (
    "recommended",
    "saved",
    "applied",
    "interviewing",
    "rejected",
    "offer",
    "archived",
)


class JobListing(Base):
    __tablename__ = "job_listings"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_job_listings_provider_external"),
        CheckConstraint(
            "remote_type IN ('remote','hybrid','onsite','unknown')", name="remote_type_valid"
        ),
        Index("ix_job_listings_last_seen_at", "last_seen_at"),
        Index("ix_job_listings_posted_at", "posted_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    # Normalised title + company + location: the same opening from two sources shares it.
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    remote_type: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    employment_type: Mapped[str | None] = mapped_column(String(30))
    seniority: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Rule-based analysis of the posting (jobs/analysis.py): {"required": [...],
    # "preferred": [...], "mentioned": [...], "min_years": n | null, "seniority": s | null}
    skills: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    salary_currency: Mapped[str | None] = mapped_column(String(10))
    salary_period: Mapped[str | None] = mapped_column(String(10))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    apply_url: Mapped[str | None] = mapped_column(Text)
    source_name: Mapped[str] = mapped_column(String(60), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # float32 vector of title + skills + description excerpt (multilingual model).
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    embedding_model: Mapped[str | None] = mapped_column(String(120))


class JobFetchLog(Base):
    __tablename__ = "job_fetch_log"
    __table_args__ = (
        Index("ix_job_fetch_log_provider_query", "provider", "query_key", "fetched_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    query_key: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # ok | error | skipped
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(String(200))
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class JobApplication(TimestampMixin, Base):
    __tablename__ = "job_applications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('recommended','saved','applied','interviewing','rejected','offer',"
            "'archived')",
            name="status_valid",
        ),
        UniqueConstraint("user_id", "listing_id", name="uq_job_applications_user_listing"),
        Index("ix_job_applications_user_id_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # SET NULL: if the shared listing is purged, the user's record keeps its snapshot.
    listing_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("job_listings.id", ondelete="SET NULL")
    )
    # The practice target created from this opening ("prepare for this interview").
    job_target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("job_targets.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="saved")
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    match: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
