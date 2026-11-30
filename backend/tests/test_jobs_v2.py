"""Job providers (normalisation, safety), ranking, recommendations and application tracking."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.recommendations import aggregator
from app.recommendations.models import JobListing
from app.recommendations.providers import (
    ALL_PROVIDERS,
    BOARD_ID,
    Greenhouse,
    JobQuery,
    html_to_text,
)
from app.recommendations.ranking import CandidateProfile, ListingView, score_listing, title_score
from tests.conftest import CSRF, register

NOW = datetime.now(UTC)

FIXTURES = {
    "www.arbeitnow.com": {
        "data": [
            {
                "slug": "be-1",
                "company_name": "Acme",
                "title": "Backend Engineer (Python)",
                "description": "<p>Requirements: Python, PostgreSQL</p>",
                "remote": True,
                "url": "https://www.arbeitnow.com/jobs/be-1",
                "tags": ["python"],
                "job_types": ["full time"],
                "location": "Berlin",
                "created_at": 1795000000,
            }
        ]
    },
    "himalayas.app": {
        "jobs": [
            {
                "title": "Senior Backend Engineer",
                "companyName": "Hima",
                "applicationLink": "https://himalayas.app/jobs/x",
                "guid": "h1",
                "seniority": ["Senior"],
                "locationRestrictions": ["Egypt"],
                "employmentType": "Full Time",
                "description": "Python, Docker",
                "pubDate": 1795000000,
                "minSalary": 50000,
                "maxSalary": 70000,
                "currency": "USD",
            }
        ]
    },
    "jobicy.com": {
        "jobs": [
            {
                "id": 7,
                "url": "https://jobicy.com/jobs/7",
                "jobTitle": "Data &amp; ML Engineer",
                "companyName": "Jobi",
                "jobGeo": "EMEA",
                "jobLevel": "Mid",
                "jobDescription": "<b>SQL</b>",
                "pubDate": "2026-11-20T10:00:00+00:00",
            }
        ]
    },
    "remoteok.com": [
        {"legal": "notice"},
        {
            "id": "r1",
            "position": "Python Developer",
            "company": "ROK",
            "url": "https://remoteok.com/r1",
            "apply_url": "https://remoteok.com/apply/r1",
            "description": "FastAPI",
            "tags": ["python"],
            "date": "2026-11-21T00:00:00+00:00",
            "salary_min": 60000,
        },
    ],
    "boards-api.greenhouse.io": {
        "jobs": [
            {
                "id": 9,
                "title": "Software Engineer, Backend",
                "absolute_url": "https://boards.greenhouse.io/gl/jobs/9",
                "location": {"name": "Remote, EMEA"},
                "company_name": "GitLab",
                "content": "&lt;p&gt;Ruby and Go&lt;/p&gt;",
                "first_published": "2026-11-01T00:00:00Z",
            }
        ]
    },
    "api.lever.co": [
        {
            "id": "lv1",
            "text": "Backend Engineer",
            "hostedUrl": "https://jobs.lever.co/x/lv1",
            "applyUrl": "https://jobs.lever.co/x/lv1/apply",
            "categories": {"location": "London", "commitment": "Full-time", "team": "Eng"},
            "descriptionPlain": "Python",
            "lists": [],
            "workplaceType": "hybrid",
            "createdAt": 1795000000000,
        }
    ],
    "api.ashbyhq.com": {
        "jobs": [
            {
                "id": "a1",
                "title": " Backend Engineer ",
                "jobUrl": "https://jobs.ashbyhq.com/r/a1",
                "applyUrl": "https://jobs.ashbyhq.com/r/a1/apply",
                "location": "NYC",
                "isRemote": True,
                "employmentType": "FullTime",
                "descriptionPlain": "Go",
                "publishedAt": "2026-11-10T00:00:00Z",
                "isListed": True,
            }
        ]
    },
    "remotive.com": {
        "jobs": [
            {
                "id": 3,
                "url": "https://remotive.com/j/3",
                "title": "API Engineer",
                "company_name": "Remo",
                "candidate_required_location": "Worldwide",
                "job_type": "full_time",
                "description": "<p>Python</p>",
                "publication_date": "2026-11-15T00:00:00",
            }
        ]
    },
}


def _client() -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps(FIXTURES[request.url.host]).encode())

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    "key",
    ["arbeitnow", "himalayas", "jobicy", "remoteok", "greenhouse", "lever", "ashby", "remotive"],
)
def test_providers_normalise_their_feeds(key: str) -> None:
    settings = get_settings()
    jobs = ALL_PROVIDERS[key].fetch(_client(), JobQuery("backend engineer"), settings)
    assert jobs, key
    job = jobs[0]
    assert job.provider == key and job.title.strip() == job.title and job.url.startswith("https://")
    assert job.source_name and job.company
    assert "<" not in job.description  # HTML reduced to text


def test_specific_normalisation_details() -> None:
    s = get_settings()
    hima = ALL_PROVIDERS["himalayas"].fetch(_client(), JobQuery("x"), s)[0]
    assert (hima.remote_type, hima.seniority, hima.salary_min, hima.employment_type) == (
        "remote",
        "senior",
        50000.0,
        "full_time",
    )
    assert hima.posted_at is not None and hima.posted_at.year == 2026
    jobicy = ALL_PROVIDERS["jobicy"].fetch(_client(), JobQuery("x"), s)[0]
    assert jobicy.title == "Data & ML Engineer"
    rok = ALL_PROVIDERS["remoteok"].fetch(_client(), JobQuery("x"), s)
    assert (
        len(rok) == 1 and rok[0].apply_url == "https://remoteok.com/apply/r1"
    )  # legal notice skipped
    lever = ALL_PROVIDERS["lever"].fetch(_client(), JobQuery("x"), s)[0]
    assert lever.remote_type == "hybrid" and lever.employment_type == "full_time"


def test_board_identifiers_are_validated_to_prevent_ssrf() -> None:
    settings = get_settings()
    original = settings.greenhouse_boards
    try:
        settings.greenhouse_boards = "gitlab,evil.com/../x,http://169.254.169.254,ok-board"
        assert Greenhouse.boards(settings) == ["gitlab", "ok-board"]
    finally:
        settings.greenhouse_boards = original
    assert not BOARD_ID.match("../etc") and not BOARD_ID.match("a.b")


def test_keyed_providers_and_remotive_are_opt_in() -> None:
    settings = get_settings()
    assert not ALL_PROVIDERS["adzuna"].enabled(settings) and not ALL_PROVIDERS["jooble"].enabled(
        settings
    )
    assert "remotive" not in settings.csv(settings.job_providers)


def test_html_to_text_and_fingerprints() -> None:
    assert (
        html_to_text("<p>Hello&nbsp;<b>world</b></p><ul><li>One</li></ul>") == "Hello world\n\nOne"
    )
    a = aggregator.fingerprint("Senior Backend Engineer (Remote)", "Acme Inc.", "Berlin")
    b = aggregator.fingerprint("Backend Engineer", "ACME INC", "berlin, DE")
    assert a == b  # same opening from two sources


def _view(**kw) -> ListingView:
    base = dict(
        title="Backend Engineer",
        location="Remote",
        remote_type="remote",
        seniority=None,
        required=["Python", "PostgreSQL", "Docker"],
        preferred=["Redis"],
        mentioned=[],
        min_years=3,
        posted_at=NOW - timedelta(days=2),
        embedding=None,
    )
    base.update(kw)
    return ListingView(**base)


def test_ranking_is_explainable_and_rewards_fit() -> None:
    me = CandidateProfile(
        skills={"Python", "PostgreSQL", "Redis"},
        titles=["Backend Engineer"],
        level=2,
        years=4,
        locations=["Cairo"],
        remote_preference="remote",
    )
    good = score_listing(me, _view())
    poor = score_listing(
        me,
        _view(
            title="Senior Staff iOS Engineer",
            required=["Swift", "Objective-C"],
            preferred=[],
            remote_type="onsite",
            location="Tokyo",
            min_years=10,
        ),
    )
    assert good.score > poor.score
    assert good.score % 5 == 0 and good.band in {"strong", "good"}
    assert set(good.matching_skills) >= {"Python", "PostgreSQL"} and good.missing_skills == [
        "Docker"
    ]
    assert {"seniority_above", "experience_gap", "not_remote", "role_mismatch"} <= set(
        poor.concerns
    )
    assert set(good.components) == {
        "skills",
        "title",
        "semantic",
        "seniority",
        "location",
        "experience",
        "interview",
        "recency",
    }


def test_title_match_ignores_generic_only_titles() -> None:
    """A past title "Junior Developer" normalises to "developer"; it must not make
    "Developer Relations" look like the same job (seen in the live smoke test)."""
    titles = ["Backend Engineer", "Software Engineer", "Junior Developer"]
    assert title_score(titles, "Senior Developer Relations, Twitter Brand Rep") < 0.3
    assert title_score(titles, "Backend Engineer - Fully Remote") >= 0.9
    assert title_score(["Java Developer"], "JavaScript Developer") < 0.9  # whole words only


def _insert_listings() -> list[str]:
    with get_sessionmaker()() as db:
        rows = []
        for i, (title, company, required, remote) in enumerate(
            [
                ("Backend Engineer", "Acme", ["Python", "PostgreSQL", "REST APIs"], "remote"),
                ("Backend Engineer", "Acme", ["Python"], "remote"),  # same opening on another board
                ("Senior Sales Director", "Bigco", [], "onsite"),
                ("Python Developer", "Snake", ["Python", "SQL"], "hybrid"),
            ]
        ):
            row = JobListing(
                provider=["arbeitnow", "himalayas", "greenhouse", "lever"][i],
                external_id=f"x{i}",
                fingerprint=aggregator.fingerprint(title, company, "Cairo"),
                title=title,
                company=company,
                location="Cairo",
                remote_type=remote,
                description=("We need " + ", ".join(required) + ". ") * (5 if i != 1 else 1),
                skills={"required": required, "preferred": [], "mentioned": [], "min_years": None},
                tags=[],
                url=f"https://example.org/{i}",
                apply_url=f"https://example.org/{i}/apply",
                source_name=["Arbeitnow", "Himalayas", "Greenhouse", "Lever"][i],
                posted_at=NOW - timedelta(days=i),
            )
            db.add(row)
            rows.append(row)
        db.commit()
        return [str(r.id) for r in rows]


def _profile(client: TestClient) -> None:
    client.put(
        "/api/career/preferences",
        json={"target_roles": ["Backend Engineer"], "remote_preference": "remote"},
        headers=CSRF,
    )


def test_recommendations_rank_dedupe_and_filter(client: TestClient) -> None:
    register(client)
    assert client.get("/api/recommendations").json()["needs_profile"] is True
    _profile(client)
    ids = _insert_listings()
    body = client.get("/api/recommendations?min_score=0").json()
    titles = [i["title"] for i in body["items"]]
    assert titles.count("Backend Engineer") == 1  # duplicates merged
    top = body["items"][0]
    assert top["title"] == "Backend Engineer" and top["also_on"] == ["Himalayas"]
    assert top["match"]["components"] and top["source_name"] == "Arbeitnow"
    assert titles.index("Senior Sales Director") > titles.index("Backend Engineer")
    relevant = client.get("/api/recommendations").json()
    assert "Senior Sales Director" not in [
        i["title"] for i in relevant["items"]
    ]  # below relevance floor
    hybrid = client.get("/api/recommendations?min_score=0&remote=hybrid").json()
    assert [i["title"] for i in hybrid["items"]] == ["Python Developer"]
    assert client.get("/api/recommendations?min_score=0&q=snake").json()["total"] == 1
    detail = client.get(f"/api/recommendations/{ids[0]}").json()
    assert (
        "REST APIs" in detail["description"] and detail["match"]["score"] == top["match"]["score"]
    )


def test_application_tracking_lifecycle(client: TestClient) -> None:
    register(client)
    _profile(client)
    ids = _insert_listings()
    created = client.post("/api/applications", json={"listing_id": ids[0]}, headers=CSRF)
    assert created.status_code == 201
    app = created.json()
    assert (
        app["status"] == "saved"
        and app["snapshot"]["company"] == "Acme"
        and app["match"]["score"] > 0
    )
    applied = client.patch(
        f"/api/applications/{app['id']}",
        json={"status": "applied", "notes": "Sent CV"},
        headers=CSRF,
    ).json()
    assert (
        applied["status"] == "applied" and applied["applied_at"] and applied["notes"] == "Sent CV"
    )
    again = client.post(
        "/api/applications", json={"listing_id": ids[0], "status": "interviewing"}, headers=CSRF
    ).json()
    assert again["id"] == app["id"] and again["status"] == "interviewing"  # no duplicates
    listing = client.get("/api/recommendations?min_score=0").json()["items"][0]
    assert listing["application"]["status"] == "interviewing"
    prepared = client.post(f"/api/applications/{app['id']}/prepare", headers=CSRF).json()
    job = client.get(f"/api/jobs/{prepared['job_id']}").json()
    assert job["title"].startswith("Backend Engineer") and job["source"] == "pasted"
    assert (
        client.post(f"/api/applications/{app['id']}/prepare", headers=CSRF).json() == prepared
    )  # idempotent
    counts = client.get("/api/applications").json()["counts"]
    assert counts == {"interviewing": 1}
    assert client.delete(f"/api/applications/{app['id']}", headers=CSRF).status_code == 204


def test_applications_are_private(client: TestClient) -> None:
    register(client)
    ids = _insert_listings()
    app = client.post("/api/applications", json={"listing_id": ids[0]}, headers=CSRF).json()
    from app.main import app as fastapi_app

    with TestClient(fastapi_app) as other:
        register(other, email="mallory@example.com")
        assert (
            other.patch(
                f"/api/applications/{app['id']}", json={"status": "archived"}, headers=CSRF
            ).status_code
            == 404
        )
        assert other.delete(f"/api/applications/{app['id']}", headers=CSRF).status_code == 404
        assert other.post(f"/api/applications/{app['id']}/prepare", headers=CSRF).status_code == 404
        assert other.get("/api/applications").json()["items"] == []


def test_queries_come_from_the_profile() -> None:
    from app.careers.service import CareerContext

    ctx = CareerContext(
        target_roles=["Senior Backend Engineer"],
        target_role_key="backend_engineer",
        seniority="senior",
        years_experience=5,
        skills=["Python"],
        other_skills=[],
        job_titles=[],
        summary=None,
        industries=[],
        locations=[],
        remote_preference=None,
        employment_types=[],
        language="en",
    )
    queries = aggregator.build_queries(ctx)
    assert (
        queries[0] == "backend engineer"
        and "software engineer" in queries
        and len(queries) <= aggregator.MAX_QUERIES
    )
