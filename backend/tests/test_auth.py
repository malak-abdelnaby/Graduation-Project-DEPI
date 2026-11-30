"""Tests for registration, login, sessions, password change and account deletion."""

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.auth.models import AuthSession
from app.core.config import SESSION_COOKIE_NAME
from app.db.session import get_sessionmaker
from tests.conftest import CSRF, register


def test_register_logs_the_user_in(client: TestClient) -> None:
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ada@example.com"
    assert body["display_name"] == "Ada"
    assert "password" not in str(body)

    cookie_header = response.headers["set-cookie"]
    assert SESSION_COOKIE_NAME in cookie_header
    assert "HttpOnly" in cookie_header
    assert "samesite=lax" in cookie_header.lower()

    assert client.get("/api/auth/me").json()["email"] == "ada@example.com"


def test_email_is_case_insensitive_and_unique(client: TestClient) -> None:
    assert register(client, email="Ada@Example.com").status_code == 201
    duplicate = register(client, email="ada@example.COM")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_taken"


def test_short_password_is_rejected(client: TestClient) -> None:
    response = register(client, password="short")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "password_too_short"


def test_invalid_email_returns_field_error(client: TestClient) -> None:
    response = register(client, email="not-an-email")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["field"] == "email"


def test_password_is_stored_hashed(client: TestClient) -> None:
    register(client, password="correct horse battery")
    with get_sessionmaker()() as db:
        stored = db.execute(text("SELECT password_hash FROM users")).scalar_one()
    assert stored.startswith("$argon2id$")
    assert "correct horse battery" not in stored


def test_session_token_is_stored_hashed(client: TestClient) -> None:
    register(client)
    token = client.cookies.get(SESSION_COOKIE_NAME)
    with get_sessionmaker()() as db:
        stored = db.scalars(select(AuthSession.token_hash)).one()
    assert token and stored != token and len(stored) == 64


def test_login_with_wrong_password_gives_generic_error(client: TestClient) -> None:
    register(client)
    client.cookies.clear()
    wrong = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "wrong password!"},
        headers=CSRF,
    )
    unknown = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong password!"},
        headers=CSRF,
    )
    assert wrong.status_code == unknown.status_code == 401
    # Same message either way: the response must not reveal which emails are registered.
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_login_and_logout(client: TestClient) -> None:
    register(client)
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "correct horse battery"},
        headers=CSRF,
    )
    assert login.status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    old_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert client.post("/api/auth/logout", headers=CSRF).status_code == 204
    # The server-side session is gone, so even a stolen copy of the old cookie is useless.
    client.cookies.set(SESSION_COOKIE_NAME, old_token or "")
    assert client.get("/api/auth/me").status_code == 401


def test_requests_without_csrf_header_are_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login", json={"email": "ada@example.com", "password": "whatever123"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_header_missing"


def test_login_is_rate_limited(client: TestClient) -> None:
    payload = {"email": "ada@example.com", "password": "wrong password!"}
    statuses = [
        client.post("/api/auth/login", json=payload, headers=CSRF).status_code for _ in range(11)
    ]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


def test_change_password_logs_out_other_sessions(client: TestClient) -> None:
    register(client)
    from app.main import app

    with TestClient(app) as other_browser:
        other_browser.post(
            "/api/auth/login",
            json={"email": "ada@example.com", "password": "correct horse battery"},
            headers=CSRF,
        )
        assert other_browser.get("/api/auth/me").status_code == 200

        response = client.post(
            "/api/auth/change-password",
            json={
                "current_password": "correct horse battery",
                "new_password": "a brand new passphrase",
            },
            headers=CSRF,
        )
        assert response.status_code == 204
        assert client.get("/api/auth/me").status_code == 200  # this browser stays logged in
        assert other_browser.get("/api/auth/me").status_code == 401  # the other one doesn't

    client.cookies.clear()
    relogin = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "a brand new passphrase"},
        headers=CSRF,
    )
    assert relogin.status_code == 200


def test_change_password_requires_current_password(client: TestClient) -> None:
    register(client)
    response = client.post(
        "/api/auth/change-password",
        json={"current_password": "not my password", "new_password": "a brand new passphrase"},
        headers=CSRF,
    )
    assert response.status_code == 401


def test_delete_account_removes_all_rows(client: TestClient) -> None:
    register(client)
    wrong = client.request(
        "DELETE", "/api/auth/account", json={"password": "not my password"}, headers=CSRF
    )
    assert wrong.status_code == 401

    response = client.request(
        "DELETE", "/api/auth/account", json={"password": "correct horse battery"}, headers=CSRF
    )
    assert response.status_code == 204
    with get_sessionmaker()() as db:
        for table in ("users", "auth_sessions", "candidate_profiles"):
            assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0  # noqa: S608


def test_email_limit_does_not_lock_out_other_accounts(client: TestClient) -> None:
    """Many failures for one email must not block a different user on the same network."""
    payload = {"email": "ada@example.com", "password": "wrong password!"}
    for _ in range(10):
        client.post("/api/auth/login", json=payload, headers=CSRF)
    other = {"email": "grace@example.com", "password": "wrong password!"}
    assert client.post("/api/auth/login", json=other, headers=CSRF).status_code == 401
