"""Recommendations (rank cached listings for a user) and application tracking."""

import logging
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, defer, undefer

from app.auth.models import User
from app.careers.service import CareerContext, load_career_context
from app.core import background
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_sessionmaker
from app.evaluation.models import SessionReport
from app.interviews.models import InterviewSession
from app.jobs.schemas import JobCreate
from app.jobs.service import create_job
from app.ml.embeddings import embed_multilingual
from app.recommendations import aggregator
from app.recommendations.models import JobApplication, JobFetchLog, JobListing
from app.recommendations.providers import ALL_PROVIDERS, enabled_providers
from app.recommendations.ranking import LEVELS, CandidateProfile, ListingView, Match, score_listing
from app.recommendations.schemas import (
    ApplicationCreate,
    ApplicationOut,
    ApplicationRef,
    ApplicationsOut,
    ApplicationUpdate,
    ListingDetailOut,
    ListingOut,
    MatchOut,
    ProviderStatus,
    RecommendationsOut,
    Salary,
)

logger = logging.getLogger(__name__)

POOL_LIMIT = 4000
DEFAULT_MIN_SCORE = 40


# ---------- candidate profile for ranking ----------


def _demonstrated_skills(db: Session, user: User) -> set[str]:
    """Required skills the candidate actually discussed in recent interview reports."""
    rows = db.scalars(
        select(SessionReport.content)
        .join(InterviewSession, InterviewSession.id == SessionReport.session_id)
        .where(InterviewSession.user_id == user.id)
        .order_by(SessionReport.created_at.desc())
        .limit(5)
    ).all()
    return {
        s for content in rows for s in (content.get("job_requirements") or {}).get("addressed", [])
    }


def _profile_text(ctx: CareerContext) -> str:
    parts = [
        ", ".join(ctx.target_roles),
        ", ".join(ctx.job_titles[:3]),
        ", ".join(ctx.skills[:25]),
        ", ".join(ctx.other_skills[:10]),
        ctx.summary or "",
    ]
    return ". ".join(p for p in parts if p)


def build_candidate(db: Session, user: User, ctx: CareerContext) -> CandidateProfile:
    text = _profile_text(ctx)
    embedding = None
    if text:
        try:
            embedding = embed_multilingual([text])[0]
        except Exception:  # noqa: BLE001 - semantic matching is optional
            logger.warning("profile embedding failed")
    return CandidateProfile(
        skills=set(ctx.skills),
        titles=ctx.target_roles + ctx.job_titles,
        level=LEVELS.get(ctx.seniority or ""),
        years=ctx.years_experience,
        locations=ctx.locations,
        remote_preference=ctx.remote_preference,
        demonstrated_skills=_demonstrated_skills(db, user),
        embedding=embedding,
    )


def _view(row: JobListing) -> ListingView:
    vector = np.frombuffer(row.embedding, dtype=np.float32) if row.embedding else None
    skills = row.skills or {}
    return ListingView(
        title=row.title,
        location=row.location,
        remote_type=row.remote_type,
        seniority=row.seniority,
        required=skills.get("required", []),
        preferred=skills.get("preferred", []),
        mentioned=skills.get("mentioned", []),
        min_years=skills.get("min_years"),
        posted_at=row.posted_at,
        embedding=vector if vector is not None and vector.shape[0] == 384 else None,
    )


def _excerpt(text: str, n: int = 600) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _listing_out(
    row: JobListing,
    match: Match,
    also_on: list[str],
    app: JobApplication | None,
    detail: bool = False,
) -> ListingOut:
    skills = row.skills or {}
    salary = (
        Salary(
            min=row.salary_min,
            max=row.salary_max,
            currency=row.salary_currency,
            period=row.salary_period,
        )
        if row.salary_min or row.salary_max
        else None
    )
    data: dict[str, Any] = {
        "id": row.id,
        "title": row.title,
        "company": row.company,
        "location": row.location,
        "remote_type": row.remote_type,
        "employment_type": row.employment_type,
        "seniority": row.seniority,
        "description_excerpt": _excerpt(row.description),
        "required_skills": skills.get("required", []),
        "preferred_skills": skills.get("preferred", []),
        "salary": salary,
        "posted_at": row.posted_at,
        "url": row.url,
        "apply_url": row.apply_url,
        "source_name": row.source_name,
        "provider": row.provider,
        "also_on": also_on,
        "match": MatchOut(**match.as_dict()),
        "application": ApplicationRef(id=app.id, status=app.status) if app else None,  # type: ignore[arg-type]
    }
    if detail:
        return ListingDetailOut(
            **data, description=row.description, min_years=skills.get("min_years")
        )
    return ListingOut(**data)


# ---------- refreshing ----------


def _refresh_job(user_id: uuid.UUID, force: bool) -> None:
    with get_sessionmaker()() as db:
        user = db.get(User, user_id)
        if user is None:
            return
        aggregator.refresh(db, load_career_context(db, user), force=force)


def schedule_refresh(user: User, force: bool = False) -> bool:
    return background.submit(f"jobs-refresh:{user.id}", _refresh_job, user.id, force)


def refreshing(user: User) -> bool:
    return background.is_running(f"jobs-refresh:{user.id}")


# ---------- recommendations ----------


def _active_listings(db: Session, with_description: bool = False) -> list[tuple[JobListing, int]]:
    """The cached pool with each description's size in bytes (octet_length is ~3x cheaper than
    length, which decodes every text). Descriptions are the bulk of the data
    (~1.2 s vs ~0.15 s for ~4,000 rows), so they are deferred unless a text search needs them;
    the page's rows get theirs in one query (`_load_descriptions`)."""
    now = datetime.now(UTC)
    ttl = get_settings().job_listing_ttl_days
    query = (
        select(JobListing, func.octet_length(JobListing.description))
        .where(
            JobListing.last_seen_at >= now - timedelta(days=ttl),
            or_(JobListing.expires_at.is_(None), JobListing.expires_at > now),
        )
        .order_by(JobListing.last_seen_at.desc())
        .limit(POOL_LIMIT)
    )
    if not with_description:
        query = query.options(defer(JobListing.description))
    return [(row, length or 0) for row, length in db.execute(query)]


def _load_descriptions(db: Session, rows: list[JobListing]) -> None:
    """Load the deferred descriptions of a few rows with one query (fills the same objects)."""
    if rows:
        db.scalars(
            select(JobListing)
            .where(JobListing.id.in_([r.id for r in rows]))
            .options(undefer(JobListing.description))
        ).all()


def _dedupe(rows: list[tuple[JobListing, int]]) -> list[tuple[JobListing, list[str]]]:
    groups: dict[str, list[tuple[JobListing, int]]] = defaultdict(list)
    for row, length in rows:
        groups[row.fingerprint].append((row, length))
    result = []
    for members in groups.values():
        # Show the richest copy: the longest description, then one with a salary.
        best = max(members, key=lambda m: (m[1], m[0].salary_min is not None))[0]
        others = sorted(
            {
                m.source_name
                for m, _ in members
                if m is not best and m.source_name != best.source_name
            }
        )
        result.append((best, others))
    return result


def _passes(row: JobListing, f: dict[str, Any]) -> bool:
    now = datetime.now(UTC)
    if f.get("remote") and row.remote_type != f["remote"]:
        return False
    if f.get("location") and f["location"].lower() not in row.location.lower():
        return False
    if f.get("employment_type") and row.employment_type != f["employment_type"]:
        return False
    if f.get("company") and f["company"].lower() not in row.company.lower():
        return False
    if f.get("provider") and row.provider != f["provider"]:
        return False
    if f.get("posted_within_days") and (
        row.posted_at is None or row.posted_at < now - timedelta(days=f["posted_within_days"])
    ):
        return False
    if f.get("min_salary") and not ((row.salary_max or row.salary_min or 0) >= f["min_salary"]):
        return False
    if f.get("skill"):
        skills = row.skills or {}
        if f["skill"] not in skills.get("required", []) + skills.get("preferred", []) + skills.get(
            "mentioned", []
        ):
            return False
    if f.get("q"):
        q = f["q"].lower()
        if (
            q not in row.title.lower()
            and q not in row.company.lower()
            and q not in row.description[:4000].lower()
        ):
            return False
    return True


def recommendations(
    db: Session,
    user: User,
    filters: dict[str, Any],
    page: int,
    page_size: int,
    sort: str = "match",
    min_score: int = DEFAULT_MIN_SCORE,
) -> RecommendationsOut:
    ctx = load_career_context(db, user)
    queries = aggregator.build_queries(ctx)
    needs_profile = not (ctx.skills or ctx.target_roles or ctx.job_titles)
    if not needs_profile and aggregator._plan(db, ctx, force=False):
        schedule_refresh(user)
    candidate = build_candidate(db, user, ctx)
    level_filter = filters.pop("seniority", None)

    apps = {
        a.listing_id: a
        for a in db.scalars(select(JobApplication).where(JobApplication.user_id == user.id))
    }
    scored: list[tuple[JobListing, list[str], Match]] = []
    for row, also_on in _dedupe(_active_listings(db, with_description=bool(filters.get("q")))):
        if not _passes(row, filters):
            continue
        view = _view(row)
        if level_filter:
            from app.recommendations.ranking import listing_level

            if listing_level(view) != LEVELS.get(level_filter):
                continue
        match = score_listing(candidate, view)
        # The relevance floor also needs one real signal, so generic postings can't pass on
        # neutral values alone. min_score=0 shows everything (for exploring).
        if match.score >= min_score and (match.relevant or min_score == 0):
            scored.append((row, also_on, match))

    if sort == "date":
        scored.sort(key=lambda t: t[0].posted_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    else:
        scored.sort(
            key=lambda t: (t[2].score, t[0].posted_at or datetime.min.replace(tzinfo=UTC)),
            reverse=True,
        )

    facets = {
        "remote_type": dict(Counter(r.remote_type for r, _, _ in scored)),
        "provider": dict(Counter(r.provider for r, _, _ in scored)),
        "employment_type": dict(Counter(r.employment_type or "unknown" for r, _, _ in scored)),
        "band": dict(Counter(m.band for _, _, m in scored)),
    }
    start = (page - 1) * page_size
    _load_descriptions(db, [r for r, _, _ in scored[start : start + page_size]])
    items = [
        _listing_out(r, m, also, apps.get(r.id)) for r, also, m in scored[start : start + page_size]
    ]
    return RecommendationsOut(
        items=items,
        total=len(scored),
        page=page,
        page_size=page_size,
        refreshing=refreshing(user),
        needs_profile=needs_profile,
        queries=queries,
        facets=facets,
    )


def listing_detail(db: Session, user: User, listing_id: uuid.UUID) -> ListingDetailOut:
    row = db.get(JobListing, listing_id)
    if row is None:
        raise AppError(404, "listing_not_found", "This job is no longer available.")
    ctx = load_career_context(db, user)
    match = score_listing(build_candidate(db, user, ctx), _view(row))
    app = db.scalar(
        select(JobApplication).where(
            JobApplication.user_id == user.id, JobApplication.listing_id == row.id
        )
    )
    others = db.scalars(
        select(JobListing.source_name).where(
            JobListing.fingerprint == row.fingerprint, JobListing.id != row.id
        )
    ).all()
    return _listing_out(row, match, sorted(set(others) - {row.source_name}), app, detail=True)  # type: ignore[return-value]


def provider_statuses(db: Session) -> list[ProviderStatus]:
    settings = get_settings()
    enabled = {p.key for p in enabled_providers(settings)}
    counts = dict(
        db.execute(select(JobListing.provider, func.count()).group_by(JobListing.provider)).all()
    )
    statuses = []
    for key, provider in ALL_PROVIDERS.items():
        last = db.scalar(
            select(JobFetchLog)
            .where(JobFetchLog.provider == key)
            .order_by(JobFetchLog.fetched_at.desc())
            .limit(1)
        )
        statuses.append(
            ProviderStatus(
                key=key,
                source_name=provider.source_name,
                enabled=key in enabled,
                last_fetched_at=last.fetched_at if last else None,
                last_status=last.status if last else None,
                listings=counts.get(key, 0),
            )
        )
    return statuses


# ---------- application tracking ----------


def _app_out(app: JobApplication) -> ApplicationOut:
    return ApplicationOut.model_validate(app, from_attributes=True)


def _get_app(db: Session, user: User, app_id: uuid.UUID) -> JobApplication:
    app = db.scalar(
        select(JobApplication).where(JobApplication.id == app_id, JobApplication.user_id == user.id)
    )
    if app is None:
        raise AppError(404, "application_not_found", "Application not found.")
    return app


def list_applications(db: Session, user: User, status: str | None) -> ApplicationsOut:
    query = select(JobApplication).where(JobApplication.user_id == user.id)
    if status:
        query = query.where(JobApplication.status == status)
    items = list(db.scalars(query.order_by(JobApplication.status_changed_at.desc()).limit(500)))
    counts = dict(
        db.execute(
            select(JobApplication.status, func.count())
            .where(JobApplication.user_id == user.id)
            .group_by(JobApplication.status)
        ).all()
    )
    return ApplicationsOut(items=[_app_out(a) for a in items], counts=counts)


def create_application(db: Session, user: User, body: ApplicationCreate) -> ApplicationOut:
    row = db.get(JobListing, body.listing_id)
    if row is None:
        raise AppError(404, "listing_not_found", "This job is no longer available.")
    existing = db.scalar(
        select(JobApplication).where(
            JobApplication.user_id == user.id, JobApplication.listing_id == row.id
        )
    )
    if existing is not None:
        return update_application(
            db, user, existing.id, ApplicationUpdate(status=body.status, notes=body.notes)
        )
    if (
        db.scalar(
            select(func.count())
            .select_from(JobApplication)
            .where(JobApplication.user_id == user.id)
        )
        or 0
    ) >= 500:
        raise AppError(
            409, "too_many_applications", "You are tracking too many jobs. Archive or delete some."
        )
    match = score_listing(build_candidate(db, user, load_career_context(db, user)), _view(row))
    now = datetime.now(UTC)
    app = JobApplication(
        user_id=user.id,
        listing_id=row.id,
        status=body.status,
        notes=body.notes,
        snapshot={
            "title": row.title,
            "company": row.company,
            "location": row.location,
            "remote_type": row.remote_type,
            "url": row.url,
            "apply_url": row.apply_url,
            "source_name": row.source_name,
            "posted_at": row.posted_at.isoformat() if row.posted_at else None,
            "salary": {
                "min": row.salary_min,
                "max": row.salary_max,
                "currency": row.salary_currency,
                "period": row.salary_period,
            }
            if row.salary_min or row.salary_max
            else None,
            "required_skills": (row.skills or {}).get("required", []),
        },
        match={
            k: v
            for k, v in match.as_dict().items()
            if k in {"score", "band", "matching_skills", "missing_skills", "concerns"}
        },
        status_changed_at=now,
        applied_at=now if body.status == "applied" else None,
    )
    db.add(app)
    db.commit()
    db.refresh(app)
    return _app_out(app)


def update_application(
    db: Session, user: User, app_id: uuid.UUID, body: ApplicationUpdate
) -> ApplicationOut:
    app = _get_app(db, user, app_id)
    if body.status and body.status != app.status:
        app.status = body.status
        app.status_changed_at = datetime.now(UTC)
        if body.status == "applied" and app.applied_at is None:
            app.applied_at = app.status_changed_at
    if body.notes is not None:
        app.notes = body.notes.strip() or None
    db.commit()
    db.refresh(app)
    return _app_out(app)


def delete_application(db: Session, user: User, app_id: uuid.UUID) -> None:
    db.delete(_get_app(db, user, app_id))
    db.commit()


def prepare_interview(db: Session, user: User, app_id: uuid.UUID) -> uuid.UUID:
    """Create (once) a practice target from the opening, for a tailored mock interview."""
    app = _get_app(db, user, app_id)
    if app.job_target_id is not None:
        return app.job_target_id
    listing = db.get(JobListing, app.listing_id) if app.listing_id else None
    description = listing.description if listing else ""
    snapshot = app.snapshot
    if len(description.strip()) < 100:
        skills = ", ".join(snapshot.get("required_skills") or [])
        where = snapshot.get("location") or "location not given"
        description = (
            f"{snapshot.get('title')} at {snapshot.get('company')} ({where}).\n"
            f"Requirements: {skills or 'not listed in the posting'}.\n" + description
        ).ljust(100, " ")
    job = create_job(
        db,
        user,
        JobCreate(
            title=f"{snapshot.get('title')} · {snapshot.get('company')}"[:200],
            description=description[:20000],
        ),
    )
    app.job_target_id = job.id
    db.commit()
    return job.id
