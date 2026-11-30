"""HTTP endpoints for the candidate's CV: /api/cv."""

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.cv import service
from app.cv.file_checks import MAX_CV_BYTES
from app.cv.schemas import CvOut, CvProfileData
from app.db.session import get_db
from app.nlp.skills import CATEGORIES, get_catalog

router = APIRouter(prefix="/api/cv", tags=["cv"])

# Parsing files is expensive, so uploads are limited per user.
upload_limiter = SlidingWindowRateLimiter(max_attempts=20, window_seconds=3600)


@router.get("", response_model=CvOut)
def get_cv(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CvOut:
    return service.to_out(service.require_cv(db, user))


@router.post("", response_model=CvOut, status_code=status.HTTP_201_CREATED)
def upload_cv(
    file: UploadFile = File(..., description="PDF or .docx, at most 5 MB"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CvOut:
    """Upload a CV, or replace the current one. Returns what was extracted, for review."""
    if not upload_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_uploads", "Too many uploads. Please try again later.")
    data = file.file.read(MAX_CV_BYTES + 1)  # read one byte more than allowed to detect "too big"
    cv = service.upload_cv(db, user, file.filename or "cv", data)
    return service.to_out(cv)


@router.put("/review", response_model=CvOut)
def review_cv(
    body: CvProfileData, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> CvOut:
    """Save the user's corrections to the extracted data."""
    return service.to_out(service.update_review(db, user, body))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_cv(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    service.delete_cv(db, user)


skills_router = APIRouter(prefix="/api/skills", tags=["cv"])


@skills_router.get("")
def list_skills() -> dict[str, list[dict[str, str]]]:
    """The skills taxonomy, for pickers in the UI. Public, contains no user data."""
    catalog = get_catalog()
    return {
        "skills": [
            {"name": s.name, "category": s.category, "category_label": CATEGORIES[s.category]}
            for s in sorted(catalog.skills.values(), key=lambda s: s.name.lower())
        ]
    }
