"""CV business logic: upload or replace, AI enrichment, read, review (edit), delete.

Upload flow:
1. Check the bytes (file_checks), extract text in a sandboxed child process.
2. Run the deterministic parser and save its result immediately, so the user can review
   straight away.
3. If a local AI model is configured, enrich the extraction in the background
   (ai_extraction.py) and merge it, cross-checked against the CV text.

Privacy: by default the uploaded file is never written to disk (CV_KEEP_FILE=false) and
the CV's full text is never stored; only the structured fields the user can review are.
"""

import hashlib
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core import background
from app.core.config import get_settings
from app.core.errors import AppError
from app.cv import storage
from app.cv.ai_extraction import merge_ai_extraction, run_ai_extraction
from app.cv.file_checks import detect_file_type
from app.cv.models import CvDocument
from app.cv.parser import EXTRACTION_VERSION, parse_cv
from app.cv.schemas import CvExtraction, CvOut, CvProfileData
from app.cv.text_extraction import extract_text
from app.db.session import get_sessionmaker
from app.llm.languages import detect_script_language
from app.llm.safety import looks_like_injection
from app.llm.tasks import ai_available

logger = logging.getLogger(__name__)

AI_PENDING_TIMEOUT = timedelta(minutes=15)


def _display_name(filename: str) -> str:
    # Keep the base name only, drop odd characters, and cap the length (display only).
    base = re.split(r"[\\/]", filename or "")[-1]
    return re.sub(r"[^\w.\- ()]+", "_", base)[:120] or "cv"


def get_cv(db: Session, user: User) -> CvDocument | None:
    return db.scalar(select(CvDocument).where(CvDocument.user_id == user.id))


def require_cv(db: Session, user: User) -> CvDocument:
    cv = get_cv(db, user)
    if cv is None:
        raise AppError(404, "cv_not_found", "You haven't uploaded a CV yet.")
    return cv


def to_out(cv: CvDocument) -> CvOut:
    extracted = CvExtraction.model_validate(cv.extracted)
    # A pending enrichment that never finished (e.g. the server restarted) is reported as
    # failed, so the page doesn't wait forever.
    if (
        extracted.analysis_status == "ai_pending"
        and cv.updated_at < datetime.now(UTC) - AI_PENDING_TIMEOUT
    ):
        extracted.analysis_status = "ai_failed"
    return CvOut(
        id=cv.id,
        original_filename=cv.original_filename,
        file_type=cv.file_type,
        size_bytes=cv.size_bytes,
        uploaded_at=cv.updated_at,
        extraction_version=cv.extraction_version,
        analysis_method=cv.analysis_method,
        language=cv.language,
        file_retained=cv.storage_key is not None,
        extracted=extracted,
        reviewed=CvProfileData.model_validate(cv.reviewed),
    )


def _profile_part(extraction: CvExtraction) -> CvProfileData:
    return CvProfileData.model_validate(
        extraction.model_dump(include=set(CvProfileData.model_fields))
    )


def upload_cv(db: Session, user: User, filename: str, data: bytes) -> CvDocument:
    file_type = detect_file_type(filename, data)
    text = extract_text(data, file_type)
    extraction = parse_cv(text)
    if looks_like_injection(text):
        # Logged (without content) for monitoring; the text is always handled as data anyway.
        logger.warning(
            "possible prompt injection in cv", extra={"fields": {"user_id": str(user.id)}}
        )
    use_ai = ai_available()
    extraction.analysis_status = "ai_pending" if use_ai else "rules_only"
    reviewed = _profile_part(extraction)
    digest = hashlib.sha256(data).hexdigest()

    new_key = (
        storage.save_cv_file(user.id, data, file_type) if get_settings().cv_keep_file else None
    )
    cv = get_cv(db, user)
    old_key = cv.storage_key if cv else None
    if cv is None:
        cv = CvDocument(user_id=user.id)
        db.add(cv)
    cv.original_filename = _display_name(filename)
    cv.file_type = file_type
    cv.size_bytes = len(data)
    cv.sha256 = digest
    cv.storage_key = new_key
    cv.extracted = extraction.model_dump(mode="json")
    cv.reviewed = reviewed.model_dump(mode="json")
    cv.extraction_version = EXTRACTION_VERSION
    cv.analysis_method = "rules"
    cv.language = detect_script_language(text)
    try:
        db.commit()
    except Exception:
        if new_key:
            storage.delete_file(new_key)  # don't leave an orphan file behind
        raise
    if old_key and old_key != new_key:
        storage.delete_file(old_key)  # replacing a CV removes the old file
    db.refresh(cv)
    logger.info(
        "cv uploaded",
        extra={
            "fields": {
                "user_id": str(user.id),
                "file_type": file_type,
                "skills_found": len(extraction.skills),
                "ai": use_ai,
            }
        },
    )
    if use_ai:
        # The text lives only in memory for the duration of the job.
        background.submit(f"cv-enrich:{cv.id}", enrich_cv, cv.id, digest, text)
    return cv


def enrich_cv(cv_id: uuid.UUID, digest: str, text: str) -> None:
    """Background job: AI extraction, merged into the stored result if still current."""
    result = run_ai_extraction(text)
    with get_sessionmaker()() as db:
        cv = db.get(CvDocument, cv_id)
        if cv is None or cv.sha256 != digest:
            return  # the CV was replaced or deleted meanwhile
        rules = CvExtraction.model_validate(cv.extracted)
        if result.value is None or result.source != "ai":
            rules.analysis_status = "ai_failed"
            rules.notes = rules.notes + [
                "The AI analysis wasn't available; only the rule-based extraction was used."
            ]
            cv.extracted = rules.model_dump(mode="json")
            db.commit()
            return
        merged = merge_ai_extraction(rules, result.value, text, result.provider)
        untouched = CvProfileData.model_validate(cv.reviewed) == _profile_part(rules)
        if untouched:
            cv.reviewed = _profile_part(merged).model_dump(mode="json")
        else:
            # The user already edited the review: offer the AI fields as suggestions only.
            merged.suggestions = {
                k: v
                for k, v in _profile_part(merged).model_dump(mode="json").items()
                if v and v != cv.reviewed.get(k)
            }
        cv.extracted = merged.model_dump(mode="json")
        cv.analysis_method = "ai+rules"
        db.commit()


def update_review(db: Session, user: User, data: CvProfileData) -> CvDocument:
    cv = require_cv(db, user)
    cv.reviewed = data.model_dump(mode="json")
    extracted = CvExtraction.model_validate(cv.extracted)
    if extracted.suggestions:
        extracted.suggestions = {}  # the user has reviewed everything they want to keep
        cv.extracted = extracted.model_dump(mode="json")
    db.commit()
    db.refresh(cv)
    return cv


def delete_cv(db: Session, user: User) -> None:
    cv = require_cv(db, user)
    key = cv.storage_key
    db.delete(cv)
    db.commit()
    if key:
        storage.delete_file(key)
