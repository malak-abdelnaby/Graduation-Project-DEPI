"""Job description analysis, predefined roles and CV comparison."""

from fastapi.testclient import TestClient

from app.jobs.analysis import analyse_description, get_roles
from app.nlp.skills import get_catalog
from app.questions.competencies import COMPETENCIES
from tests.conftest import CSRF, register
from tests.documents import make_docx

JOB_TEXT = """About the role
We are a small team building tools for clinics. You will work closely with product and
design to ship features end to end.

What you'll do
- Design and build REST APIs used by our web and mobile apps
- Mentor junior engineers and review code

Requirements
- 5+ years of experience in backend development
- Strong Python and PostgreSQL skills
- Experience with Docker

Nice to have
- Kubernetes or AWS experience
- Familiarity with React
"""


def test_analysis_separates_required_and_preferred_skills() -> None:
    result = analyse_description("Senior Backend Engineer", JOB_TEXT)
    assert {"Python", "PostgreSQL", "Docker"} <= set(result.required_skills)
    assert {"Kubernetes", "AWS", "React"} <= set(result.preferred_skills)
    assert "REST APIs" in result.all_skills
    assert result.seniority == "senior"
    assert result.min_years == 5
    assert {"teamwork", "leadership", "ownership"} <= set(result.competencies)
    assert result.closest_role_key == "backend_engineer"
    assert any("REST APIs" in r for r in result.responsibilities)


def test_lead_as_a_verb_does_not_set_seniority() -> None:
    text = "You will lead projects and work with Python and SQL every day. " * 3
    assert analyse_description("Data Analyst", text).seniority is None


def test_predefined_roles_reference_known_skills_and_competencies() -> None:
    catalog = get_catalog()
    for role in get_roles().values():
        assert all(s in catalog.skills for s in role.required_skills + role.preferred_skills), (
            role.key
        )
        assert all(c in COMPETENCIES for c in role.competencies), role.key


def test_create_job_from_description_and_compare_with_cv(client: TestClient) -> None:
    register(client)
    client.post(
        "/api/cv",
        files={"file": ("cv.docx", make_docx(), "application/octet-stream")},
        headers=CSRF,
    )
    response = client.post(
        "/api/jobs",
        json={"title": "Senior Backend Engineer", "description": JOB_TEXT},
        headers=CSRF,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    matches = {m["skill"]: m for m in body["comparison"]["matches"]}
    assert matches["Python"] == {"skill": "Python", "importance": "required", "found_in_cv": True}
    assert matches["Kubernetes"]["found_in_cv"] is False
    assert body["comparison"]["has_cv"] is True
    assert client.get("/api/jobs").json()[0]["id"] == body["id"]


def test_create_job_from_predefined_role(client: TestClient) -> None:
    register(client)
    response = client.post("/api/jobs", json={"role_key": "data_analyst"}, headers=CSRF)
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Data Analyst"
    assert "SQL" in body["analysis"]["required_skills"]
    assert body["comparison"]["has_cv"] is False


def test_job_input_validation(client: TestClient) -> None:
    register(client)
    both = {"role_key": "data_analyst", "description": JOB_TEXT}
    assert client.post("/api/jobs", json=both, headers=CSRF).status_code == 422
    assert client.post("/api/jobs", json={}, headers=CSRF).status_code == 422
    short = {"description": "Python developer wanted."}
    assert client.post("/api/jobs", json=short, headers=CSRF).status_code == 422
    unknown = client.post("/api/jobs", json={"role_key": "astronaut"}, headers=CSRF)
    assert unknown.status_code == 422


def test_users_cannot_see_each_others_jobs(client: TestClient) -> None:
    register(client)
    job_id = client.post("/api/jobs", json={"role_key": "general"}, headers=CSRF).json()["id"]
    from app.main import app

    with TestClient(app) as other:
        register(other, email="grace@example.com")
        assert other.get(f"/api/jobs/{job_id}").status_code == 404
        assert other.delete(f"/api/jobs/{job_id}", headers=CSRF).status_code == 404
    assert client.get(f"/api/jobs/{job_id}").status_code == 200


def test_roles_endpoint(client: TestClient) -> None:
    roles = client.get("/api/roles").json()
    assert {r["key"] for r in roles} == set(get_roles())
