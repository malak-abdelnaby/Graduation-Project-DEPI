"""Tests for the candidate profile endpoints, including authorisation."""

from fastapi.testclient import TestClient

from tests.conftest import CSRF, register


def test_profile_requires_login(client: TestClient) -> None:
    response = client.get("/api/profile")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_profile_created_on_registration_and_updatable(client: TestClient) -> None:
    register(client, display_name="Ada")
    assert client.get("/api/profile").json() == {
        "display_name": "Ada",
        "target_role": None,
        "seniority": None,
        "preferred_language": "en",
    }
    update = {"display_name": "Ada L.", "target_role": "Backend Engineer", "seniority": "mid"}
    response = client.put("/api/profile", json=update, headers=CSRF)
    assert response.status_code == 200
    assert response.json() == {**update, "preferred_language": "en"}


def test_invalid_seniority_rejected(client: TestClient) -> None:
    register(client)
    response = client.put(
        "/api/profile", json={"display_name": "Ada", "seniority": "wizard"}, headers=CSRF
    )
    assert response.status_code == 422


def test_users_only_see_their_own_profile(client: TestClient) -> None:
    register(client, email="ada@example.com", display_name="Ada")
    from app.main import app

    with TestClient(app) as other:
        register(other, email="grace@example.com", display_name="Grace")
        assert other.get("/api/profile").json()["display_name"] == "Grace"
    assert client.get("/api/profile").json()["display_name"] == "Ada"
