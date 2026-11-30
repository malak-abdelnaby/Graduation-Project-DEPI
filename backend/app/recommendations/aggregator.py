"""Fetch, normalise, de-duplicate and store job listings from every enabled provider.

Runs as a background job (`refresh_for_user`). Search providers get a few queries built
from the career profile (target role, related titles, top skills); feed providers are
fetched once per cache window and filtered at ranking time. Every provider/query pair is
logged in `job_fetch_log`, which doubles as the cache and the rate limiter: a pair fetched
within the provider's minimum interval (or JOB_CACHE_MINUTES) is not fetched again.
"""

import hashlib
import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.careers.service import CareerContext
from app.core.config import get_settings
from app.jobs.analysis import analyse_description, get_roles
from app.ml.embeddings import embed_multilingual, multilingual_model_id
from app.recommendations.models import JobFetchLog, JobListing
from app.recommendations.providers import (
    USER_AGENT,
    JobProvider,
    JobQuery,
    NormalizedJob,
    ProviderError,
    enabled_providers,
)

logger = logging.getLogger(__name__)

MAX_QUERIES = 4
_SENIORITY_WORDS = re.compile(
    r"\b(senior|sr|junior|jr|lead|principal|staff|head of|intern|graduate|mid|ii|iii|iv)\b\.?", re.I
)
# Extra search terms per predefined role (search expansion with related titles).
RELATED_TITLES: dict[str, list[str]] = {
    "backend_engineer": [
        "backend engineer",
        "software engineer",
        "python developer",
        "api engineer",
    ],
    "frontend_engineer": [
        "frontend engineer",
        "react developer",
        "frontend developer",
        "web developer",
    ],
    "data_analyst": ["data analyst", "business intelligence analyst", "analytics", "sql analyst"],
    "data_scientist": ["data scientist", "machine learning engineer", "ml engineer", "ai engineer"],
    "product_manager": ["product manager", "product owner", "technical product manager"],
}


def normalise_title(title: str) -> str:
    text = unicodedata.normalize("NFKC", title).lower()
    text = _SENIORITY_WORDS.sub(" ", text)
    text = re.sub(r"\(.*?\)|[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def fingerprint(title: str, company: str, location: str) -> str:
    """Same opening from different sources → same fingerprint (cross-provider dedupe)."""
    # The first place name only: "Berlin, DE" and "Berlin" are the same location.
    first = re.split(r"[,/|;(]| - ", (location or "").lower())[0]
    loc = re.sub(r"[^a-z؀-ۿ]", "", first)[:20]
    raw = f"{normalise_title(title)}|{re.sub(r'[^a-z0-9]', '', company.lower())}|{loc}"
    return hashlib.sha256(raw.encode()).hexdigest()


def build_queries(ctx: CareerContext) -> list[str]:
    """Search terms from the profile: target roles, related titles, then role + top skill."""
    terms: list[str] = []
    for role in ctx.target_roles[:2]:
        terms.append(normalise_title(role))
    if ctx.target_role_key and ctx.target_role_key in RELATED_TITLES:
        terms += RELATED_TITLES[ctx.target_role_key]
    else:
        for key, predefined in get_roles().items():
            if any(normalise_title(predefined.title).split()[0] in t for t in terms):
                terms += RELATED_TITLES.get(key, [])[:2]
                break
    if not terms and ctx.job_titles:
        terms.append(normalise_title(ctx.job_titles[0]))
    if terms and ctx.skills:
        terms.append(f"{ctx.skills[0]} {terms[0].split()[-1]}".lower())
    if not terms and ctx.skills:
        terms += [s.lower() for s in ctx.skills[:2]]
    seen: list[str] = []
    for term in terms:
        term = re.sub(r"\s+", " ", term).strip()[:60]
        if term and term not in seen:
            seen.append(term)
    return seen[:MAX_QUERIES]


def _recently_fetched(db: Session, provider: JobProvider, query_key: str) -> bool:
    minutes = max(
        provider.min_interval_minutes,
        get_settings().job_cache_minutes
        if provider.supports_query
        else provider.min_interval_minutes,
    )
    since = datetime.now(UTC) - timedelta(minutes=minutes)
    return (
        db.scalar(
            select(JobFetchLog.id)
            .where(
                JobFetchLog.provider == provider.key,
                JobFetchLog.query_key == query_key,
                JobFetchLog.status == "ok",
                JobFetchLog.fetched_at >= since,
            )
            .limit(1)
        )
        is not None
    )


def _plan(db: Session, ctx: CareerContext, force: bool) -> list[tuple[JobProvider, JobQuery, str]]:
    settings = get_settings()
    queries = build_queries(ctx)
    location = ctx.locations[0] if ctx.locations else None
    remote = ctx.remote_preference == "remote"
    tasks: list[tuple[JobProvider, JobQuery, str]] = []
    for provider in enabled_providers(settings):
        if provider.supports_query:
            for term in queries[:3]:
                key = f"q:{term}|l:{location or ''}"[:300]
                if force or not _recently_fetched(db, provider, key):
                    tasks.append((provider, JobQuery(term, location, remote), key))
        else:
            key = "feed"
            if not _recently_fetched(db, provider, key):  # feeds are never force-refreshed
                tasks.append((provider, JobQuery("", None, False), key))
    return tasks


def _fetch_one(provider: JobProvider, query: JobQuery) -> list[NormalizedJob]:
    settings = get_settings()
    with httpx.Client(
        timeout=httpx.Timeout(settings.job_http_timeout_seconds, connect=5.0),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=False,
    ) as client:
        return provider.fetch(client, query, settings)


def _upsert(db: Session, jobs: list[NormalizedJob]) -> list[JobListing]:
    now = datetime.now(UTC)
    by_key = {(j.provider, j.external_id): j for j in jobs}
    if not by_key:
        return []
    existing = {
        (row.provider, row.external_id): row
        for row in db.scalars(
            select(JobListing).where(
                JobListing.provider.in_({p for p, _ in by_key}),
                JobListing.external_id.in_({e for _, e in by_key}),
            )
        )
    }
    touched: list[JobListing] = []
    for key, job in by_key.items():
        row = existing.get(key)
        if row is None:
            analysis = (
                analyse_description(job.title, f"{job.title}\n{job.description}")
                if job.description
                else None
            )
            row = JobListing(
                provider=job.provider,
                external_id=job.external_id,
                fingerprint=fingerprint(job.title, job.company, job.location),
                title=job.title,
                company=job.company,
                location=job.location,
                remote_type=job.remote_type,
                employment_type=job.employment_type,
                seniority=job.seniority or (analysis.seniority if analysis else None),
                description=job.description,
                skills={
                    "required": analysis.required_skills if analysis else [],
                    "preferred": analysis.preferred_skills if analysis else [],
                    "mentioned": analysis.mentioned_skills if analysis else [],
                    "min_years": analysis.min_years if analysis else None,
                },
                tags=job.tags,
                salary_min=job.salary_min,
                salary_max=job.salary_max,
                salary_currency=job.salary_currency,
                salary_period=job.salary_period,
                posted_at=job.posted_at,
                expires_at=job.expires_at,
                url=job.url,
                apply_url=job.apply_url,
                source_name=job.source_name[:60],
            )
            db.add(row)
        else:
            row.last_seen_at = now
            row.expires_at = job.expires_at or row.expires_at
        touched.append(row)
    db.flush()
    return touched


def _embed_missing(db: Session, limit: int = 600) -> None:
    rows = list(
        db.scalars(
            select(JobListing)
            .where(JobListing.embedding.is_(None))
            .order_by(JobListing.last_seen_at.desc())
            .limit(limit)
        )
    )
    if not rows:
        return

    def text(r: JobListing) -> str:
        skills = " ".join(r.skills.get("required", []) + r.skills.get("preferred", []))
        return f"{r.title}. {skills}. {r.description[:600]}"

    texts = [text(r) for r in rows]
    vectors = embed_multilingual(texts, cache=False)
    model_id = multilingual_model_id()
    for row, vector in zip(rows, vectors, strict=True):
        row.embedding = np.asarray(vector, dtype=np.float32).tobytes()
        row.embedding_model = model_id[:120]


def purge_expired(db: Session) -> int:
    ttl = get_settings().job_listing_ttl_days
    cutoff = datetime.now(UTC) - timedelta(days=2 * ttl)
    result = db.execute(delete(JobListing).where(JobListing.last_seen_at < cutoff))
    db.execute(delete(JobFetchLog).where(JobFetchLog.fetched_at < cutoff))
    return result.rowcount or 0  # type: ignore[attr-defined]


def refresh(db: Session, ctx: CareerContext, force: bool = False) -> dict[str, int]:
    """Fetch what is due, store it, compute embeddings. Returns new/updated counts per provider."""
    if not get_settings().job_fetch_enabled:
        return {}
    tasks = _plan(db, ctx, force)
    counts: dict[str, int] = {}
    if tasks:
        with ThreadPoolExecutor(max_workers=6, thread_name_prefix="jobs") as pool:
            futures = {pool.submit(_fetch_one, p, q): (p, key) for p, q, key in tasks}
            for future in as_completed(futures):
                provider, key = futures[future]
                try:
                    jobs = future.result()
                    stored = _upsert(db, jobs)
                    counts[provider.key] = counts.get(provider.key, 0) + len(stored)
                    db.add(
                        JobFetchLog(
                            provider=provider.key,
                            query_key=key,
                            status="ok",
                            result_count=len(stored),
                        )
                    )
                except (ProviderError, httpx.HTTPError, ValueError) as exc:
                    db.rollback()
                    db.add(
                        JobFetchLog(
                            provider=provider.key,
                            query_key=key,
                            status="error",
                            error=str(exc)[:200],
                        )
                    )
                    logger.info(
                        "job provider failed",
                        extra={"fields": {"provider": provider.key, "error": str(exc)[:100]}},
                    )
                db.commit()
    try:
        _embed_missing(db)
        purge_expired(db)
        db.commit()
    except Exception:  # noqa: BLE001 - embeddings are an optimisation; ranking works without
        db.rollback()
        logger.exception("job embedding step failed")
    return counts
