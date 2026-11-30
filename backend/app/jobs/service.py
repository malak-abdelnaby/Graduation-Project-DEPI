"""Job target business logic: create (analyse), list, read with CV comparison, delete."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.errors import AppError
from app.cv.schemas import CvProfileData
from app.cv.service import get_cv
from app.jobs.analysis import ANALYSIS_VERSION, analyse_description, analyse_role, get_roles
from app.jobs.models import JobTarget
from app.jobs.schemas import CvComparison, JobAnalysis, JobCreate, JobDetailOut, JobOut, SkillMatch

MAX_JOBS_PER_USER = 50


def to_out(job: JobTarget) -> JobOut:
    return JobOut(
        id=job.id,
        title=job.title,
        source=job.source,  # type: ignore[arg-type]
        role_key=job.role_key,
        description=job.description,
        analysis=JobAnalysis.model_validate(job.analysis),
        analysis_version=job.analysis_version,
        created_at=job.created_at,
    )


def compare_with_cv(analysis: JobAnalysis, cv_data: CvProfileData | None) -> CvComparison:
    cv_skills = set(cv_data.skills) if cv_data else set()
    matches = [
        SkillMatch(skill=skill, importance=level, found_in_cv=skill in cv_skills)  # type: ignore[arg-type]
        for level, skills in (
            ("required", analysis.required_skills),
            ("preferred", analysis.preferred_skills),
            ("mentioned", analysis.mentioned_skills),
        )
        for skill in skills
    ]
    return CvComparison(
        has_cv=cv_data is not None,
        matches=matches,
        required_found=sum(1 for m in matches if m.importance == "required" and m.found_in_cv),
        required_total=len(analysis.required_skills),
    )


def create_job(db: Session, user: User, body: JobCreate) -> JobTarget:
    count = len(db.scalars(select(JobTarget.id).where(JobTarget.user_id == user.id)).all())
    if count >= MAX_JOBS_PER_USER:
        raise AppError(409, "too_many_jobs", "You have too many saved jobs. Delete some first.")
    if body.role_key:
        role = get_roles().get(body.role_key)
        if role is None:
            raise AppError(422, "unknown_role", "That role doesn't exist.")
        job = JobTarget(
            user_id=user.id,
            title=role.title,
            source="predefined",
            role_key=role.key,
            analysis=analyse_role(role.key).model_dump(mode="json"),
        )
    else:
        description = (body.description or "").strip()
        title = (body.title or "").strip() or "Untitled job"
        job = JobTarget(
            user_id=user.id,
            title=title[:200],
            source="pasted",
            description=description,
            analysis=analyse_description(title, description).model_dump(mode="json"),
        )
    job.analysis_version = ANALYSIS_VERSION
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def list_jobs(db: Session, user: User) -> list[JobTarget]:
    return list(
        db.scalars(
            select(JobTarget)
            .where(JobTarget.user_id == user.id)
            .order_by(JobTarget.created_at.desc())
        )
    )


def get_job(db: Session, user: User, job_id: uuid.UUID) -> JobTarget:
    # Filtering by user_id means another user's job looks exactly like a missing one (404),
    # so IDs can't be probed.
    job = db.scalar(select(JobTarget).where(JobTarget.id == job_id, JobTarget.user_id == user.id))
    if job is None:
        raise AppError(404, "job_not_found", "Job not found.")
    return job


def job_detail(db: Session, user: User, job: JobTarget) -> JobDetailOut:
    cv = get_cv(db, user)
    cv_data = CvProfileData.model_validate(cv.reviewed) if cv else None
    analysis = JobAnalysis.model_validate(job.analysis)
    return JobDetailOut(**to_out(job).model_dump(), comparison=compare_with_cv(analysis, cv_data))


def delete_job(db: Session, user: User, job_id: uuid.UUID) -> None:
    db.delete(get_job(db, user, job_id))
    db.commit()
