"""HTTP endpoints for target jobs (/api/jobs) and predefined roles (/api/roles)."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.db.session import get_db
from app.jobs import service
from app.jobs.analysis import get_roles
from app.jobs.schemas import JobCreate, JobDetailOut, JobOut, RoleOut

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
roles_router = APIRouter(prefix="/api/roles", tags=["jobs"])


@roles_router.get("", response_model=list[RoleOut])
def list_roles() -> list[RoleOut]:
    return [
        RoleOut(**{k: getattr(r, k) for k in RoleOut.model_fields}) for r in get_roles().values()
    ]


@router.get("", response_model=list[JobOut])
def list_jobs(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[JobOut]:
    return [service.to_out(job) for job in service.list_jobs(db, user)]


@router.post("", response_model=JobDetailOut, status_code=status.HTTP_201_CREATED)
def create_job(
    body: JobCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> JobDetailOut:
    """Analyse a pasted job description, or save a predefined role as a target."""
    return service.job_detail(db, user, service.create_job(db, user, body))


@router.get("/{job_id}", response_model=JobDetailOut)
def get_job(
    job_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> JobDetailOut:
    """The job's analysis plus a comparison with the skills in your reviewed CV."""
    return service.job_detail(db, user, service.get_job(db, user, job_id))


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    service.delete_job(db, user, job_id)
