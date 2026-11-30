"""Business logic for accounts and sessions. No HTTP details here: the router handles those."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import AuthSession, User
from app.auth.security import hash_password, hash_token, new_session_token, verify_password
from app.core.config import Settings
from app.core.errors import AppError
from app.cv import storage
from app.profiles.models import CandidateProfile

logger = logging.getLogger(__name__)

# Refresh last_seen_at / expiry at most this often, to avoid a DB write on every request.
_TOUCH_INTERVAL = timedelta(minutes=5)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_new_password(password: str, settings: Settings) -> None:
    # Length is the rule that matters most (NIST SP 800-63B); no composition rules.
    if len(password) < settings.password_min_length:
        raise AppError(
            422,
            "password_too_short",
            f"Password must be at least {settings.password_min_length} characters.",
        )


def register_user(
    db: Session, email: str, password: str, display_name: str, settings: Settings
) -> User:
    validate_new_password(password, settings)
    user = User(email=normalize_email(email), password_hash=hash_password(password))
    db.add(user)
    try:
        db.flush()  # assigns user.id and hits the unique constraint now, not at commit
    except IntegrityError:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.") from None
    db.add(CandidateProfile(user_id=user.id, display_name=display_name.strip()))
    db.commit()
    logger.info("user registered", extra={"fields": {"user_id": str(user.id)}})
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    # verify_password runs even when the user doesn't exist (constant-ish timing).
    if not verify_password(user.password_hash if user else None, password) or user is None:
        # Same message for unknown email and wrong password: don't reveal which emails exist.
        raise AppError(401, "invalid_credentials", "Email or password is incorrect.")
    return user


def create_session(db: Session, user: User, settings: Settings) -> str:
    """Create a login session and return the raw token (only the browser keeps it)."""
    # Housekeeping: remove sessions that have expired (for any user). Cheap thanks to the
    # index on expires_at, and it keeps the table from growing forever.
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= datetime.now(UTC)))
    token = new_session_token()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(UTC) + timedelta(hours=settings.session_ttl_hours),
        )
    )
    db.commit()
    return token


def get_user_for_token(db: Session, token: str, settings: Settings) -> User | None:
    now = datetime.now(UTC)
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if session is None:
        return None
    if session.expires_at <= now:
        db.delete(session)
        db.commit()
        return None
    # Sliding expiry: an active user stays logged in; an idle one is logged out after the TTL.
    if now - session.last_seen_at > _TOUCH_INTERVAL:
        session.last_seen_at = now
        session.expires_at = now + timedelta(hours=settings.session_ttl_hours)
        db.commit()
    return session.user


def end_session(db: Session, token: str) -> None:
    db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    db.commit()


def change_password(
    db: Session, user: User, current: str, new: str, keep_token: str, settings: Settings
) -> None:
    if not verify_password(user.password_hash, current):
        raise AppError(401, "invalid_credentials", "Current password is incorrect.")
    validate_new_password(new, settings)
    user.password_hash = hash_password(new)
    # Log out every other browser: if the password leaked, the attacker's session ends too.
    db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.token_hash != hash_token(keep_token)
        )
    )
    db.commit()
    logger.info("password changed", extra={"fields": {"user_id": str(user.id)}})


def delete_account(db: Session, user: User, password: str) -> None:
    if not verify_password(user.password_hash, password):
        raise AppError(401, "invalid_credentials", "Password is incorrect.")
    user_id = str(user.id)
    # ON DELETE CASCADE removes every row that belongs to the user (sessions, profile, CV,
    # jobs, interviews). Files aren't in the database, so they're deleted explicitly.
    db.delete(user)
    db.commit()
    storage.delete_user_files(user.id)
    logger.info("account deleted", extra={"fields": {"user_id": user_id}})


def display_name_for(db: Session, user: User) -> str:
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    return profile.display_name if profile else ""
