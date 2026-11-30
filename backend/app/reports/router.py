"""HTTP endpoint for interview reports: /api/interviews/{id}/report."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.db.session import get_db
from app.reports import progress
from app.reports.progress import ProgressOut
from app.reports.schemas import ReportOut
from app.reports.service import get_report_or_status

router = APIRouter(prefix="/api/interviews", tags=["reports"])


@router.get(
    "/{interview_id}/report",
    response_model=ReportOut,
    responses={202: {"description": "Still being built: {status, evaluated, total}"}},
)
def get_report(
    interview_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ReportOut | JSONResponse:
    """The report for a completed interview, built in the background once and then frozen.
    While it is being built, the response is 202 with evaluation progress; poll again."""
    result = get_report_or_status(db, user, interview_id)
    if isinstance(result, dict):
        return JSONResponse(status_code=202, content=result)
    return result


progress_router = APIRouter(prefix="/api/progress", tags=["reports"])


@progress_router.get("", response_model=ProgressOut)
def get_progress(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProgressOut:
    """Trends and competency averages across your completed interviews (comparable ones only)."""
    return progress.get_progress(db, user)
