"""HTTP endpoints for accounts: /api/auth/*.

Routers stay thin: they translate HTTP (JSON bodies, cookies, status codes) into calls to
`service.py`, where the actual rules live.
"""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.dependencies import get_current_user, get_session_token
from app.auth.models import User
from app.auth.schemas import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    UserOut,
)
from app.core.config import SESSION_COOKIE_NAME, Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.session import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])

_settings = get_settings()
_window = _settings.auth_rate_limit_window_seconds
# Created once per process.
# - Per email (strict): stops password guessing against one account. Can't be bypassed
#   by changing IP addresses or headers.
# - Per IP (loose): slows down one client trying many accounts. Deliberately generous,
#   because the IP is only as trustworthy as the X-Forwarded-For header (see _client_ip),
#   and many real users may share one address.
email_limiter = SlidingWindowRateLimiter(_settings.auth_rate_limit_attempts, _window)
ip_limiter = SlidingWindowRateLimiter(_settings.auth_ip_rate_limit_attempts, _window)


def _client_ip(request: Request) -> str:
    """Best-effort client address.

    The Next.js proxy passes on X-Forwarded-For. Next.js only fills it in when the incoming
    request didn't already have one, so a client talking to Intervo directly could fake it.
    In production, put a reverse proxy in front that *overwrites* the header with the
    real address (docs/DEPLOYMENT.md, section 5). Behind Docker port publishing, all
    clients may also appear to come from one gateway address.
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_rate_limit(email: str | None, request: Request) -> None:
    # Evaluate both limiters (no short-circuit) so each one records the attempt.
    results = [ip_limiter.hit(f"ip:{_client_ip(request)}")]
    if email is not None:
        results.append(email_limiter.hit(f"email:{service.normalize_email(email)}"))
    if not all(results):
        raise AppError(429, "too_many_attempts", "Too many attempts. Please wait a few minutes.")


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,  # JavaScript can't read it, so XSS can't steal it
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def _user_out(db: Session, user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, display_name=service.display_name_for(db, user))


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    _check_rate_limit(None, request)
    user = service.register_user(db, body.email, body.password, body.display_name, settings)
    _set_session_cookie(response, service.create_session(db, user, settings), settings)
    return _user_out(db, user)


@router.post("/login", response_model=UserOut)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    _check_rate_limit(body.email, request)
    user = service.authenticate(db, body.email, body.password)
    _set_session_cookie(response, service.create_session(db, user, settings), settings)
    return _user_out(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        service.end_session(db, token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    return _user_out(db, user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    token: str = Depends(get_session_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    service.change_password(db, user, body.current_password, body.new_password, token, settings)


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    body: DeleteAccountRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_account(db, user, body.password)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
