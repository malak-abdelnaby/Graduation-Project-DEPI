"""FastAPI dependencies that protect endpoints.

Add `user: User = Depends(get_current_user)` to any endpoint that needs a logged-in user.
FastAPI runs this function first; if there's no valid session, the request stops with 401
before the endpoint's code ever runs.
"""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.service import get_user_for_token
from app.core.config import SESSION_COOKIE_NAME, Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db


def get_session_token(request: Request) -> str:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise AppError(401, "not_authenticated", "Please log in.")
    return token


def get_current_user(
    token: str = Depends(get_session_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    user = get_user_for_token(db, token, settings)
    if user is None:
        raise AppError(401, "not_authenticated", "Your session has expired. Please log in again.")
    return user
