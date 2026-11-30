"""AI-assisted CV extraction (merging and verification), Arabic CVs, career preferences."""

from fastapi.testclient import TestClient

from app.cv.ai_extraction import (
    AiCvOutput,
    AiEducation,
    AiExperience,
    merge_ai_extraction,
    normalise_date,
)
from app.cv.parser import parse_cv
from app.llm.provider import set_llm_provider
from tests.conftest import CSRF, register
from tests.documents import SAMPLE_CV_LINES, make_docx
from tests.fakes import FakeAIProvider

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CV_TEXT = "\n".join(SAMPLE_CV_LINES)


def _ai_output(**overrides) -> AiCvOutput:
    data = {
        "full_name": None,
        "summary": "Backend engineer focused on APIs.",
        "technical_skills": ["python", "Kubernetes", "FastAPI", "Quantum Basket Weaving"],
        "soft_skills": ["communication"],
        "job_titles": ["Backend Engineer"],
        "experience": [
            AiExperience(title="Backend Engineer", company="Acme", start="Jan 2020", end="Present"),
            AiExperience(title="Chief Astronaut", company="NASA", start="2018", end="2019"),
        ],
        "education": [AiEducation(degree="BSc Computer Science")],
        "languages": ["Arabic (native)", "English (fluent)"],
        "seniority": "mid",
    }
    data.update(overrides)
    return AiCvOutput(**data)


def test_date_normalisation() -> None:
    assert normalise_date("Mar 2021") == "2021-03"
    assert normalise_date("2021/3") == "2021-03"
    assert normalise_date("present") == "present"
    assert normalise_date("حتى الآن") == "present"
    assert normalise_date("2019") == "2019"
    assert normalise_date("sometime") is None
    assert normalise_date("2999") is None


def test_merge_keeps_verified_facts_and_drops_inventions() -> None:
    rules = parse_cv(CV_TEXT)
    text = CV_TEXT + "\nBackend Engineer at Acme (2020 - now). Tools: FastAPI. BSc Computer Science"
    merged = merge_ai_extraction(rules, _ai_output(), text, "fake-ai")
    assert "Python" in merged.skills  # canonical taxonomy name
    assert "FastAPI" in merged.other_skills or "FastAPI" in merged.skills
    assert "Quantum Basket Weaving" not in merged.other_skills  # not in the CV text
    titles = [e.title for e in merged.experience]
    assert "Backend Engineer" in titles and "Chief Astronaut" not in titles  # invented job dropped
    assert any("left out" in note for note in merged.notes)
    acme = next(e for e in merged.experience if e.title == "Backend Engineer")
    assert (acme.company, acme.start, acme.end) == ("Acme", "2020-01", "present")
    assert merged.field_sources["experience"] == "ai"
    assert merged.field_confidence["skills"] == "high"
    assert merged.analysis_status == "ai_completed" and merged.ai_provider == "fake-ai"


def test_upload_with_local_ai_enriches_the_profile(client: TestClient) -> None:
    fake = FakeAIProvider(
        {
            "AiCvOutput": _ai_output(
                experience=[AiExperience(title="Backend Engineer", company=None)]
            ).model_dump()
        }
    )
    set_llm_provider(fake)
    register(client)
    body = client.post(
        "/api/cv", files={"file": ("cv.docx", make_docx(), DOCX)}, headers=CSRF
    ).json()
    # Background enrichment runs inline in tests; read the stored result.
    cv = client.get("/api/cv").json()
    assert body["extracted"]["analysis_status"] == "ai_pending"
    assert cv["analysis_method"] == "ai+rules"
    assert cv["extracted"]["analysis_status"] == "ai_completed"
    assert cv["reviewed"]["languages"] == ["Arabic (native)", "English (fluent)"]
    assert cv["reviewed"]["summary"] == "Backend engineer focused on APIs."
    # The CV text reached the model fenced as untrusted data.
    assert '<untrusted_data name="cv">' in fake.calls[0][2]


def test_failed_ai_enrichment_keeps_rule_based_result(client: TestClient) -> None:
    set_llm_provider(FakeAIProvider({}))  # every call fails
    register(client)
    client.post("/api/cv", files={"file": ("cv.docx", make_docx(), DOCX)}, headers=CSRF)
    cv = client.get("/api/cv").json()
    assert cv["extracted"]["analysis_status"] == "ai_failed"
    assert "Python" in cv["reviewed"]["skills"]


def test_arabic_cv_headings_are_recognised() -> None:
    text = "\n".join(
        [
            "أحمد علي",
            "الخبرات",
            "مهندس برمجيات Software Engineer 2020 - 2023",
            "التعليم",
            "بكالوريوس علوم الحاسب",
            "المهارات",
            "Python, SQL, Docker",
        ]
    )
    result = parse_cv(text)
    assert {"experience", "education", "skills"} <= set(result.sections_found)
    assert {"Python", "SQL", "Docker"} <= set(result.skills)
    assert result.years_experience == 3.0


def test_extended_review_fields_are_validated(client: TestClient) -> None:
    register(client)
    client.post("/api/cv", files={"file": ("cv.docx", make_docx(), DOCX)}, headers=CSRF)
    bad = client.put(
        "/api/cv/review", json={"experience": [{"title": "Dev", "start": "March"}]}, headers=CSRF
    )
    assert bad.status_code == 422
    ok = client.put(
        "/api/cv/review",
        json={
            "skills": ["Python"],
            "experience": [
                {
                    "title": "Backend Engineer",
                    "company": "Acme",
                    "start": "2020-01",
                    "end": "present",
                }
            ],
            "education_details": [{"degree": "BSc", "end_year": 2019}],
            "languages": ["Arabic"],
            "remote_preference": "remote",
        },
        headers=CSRF,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["reviewed"]["experience"][0]["company"] == "Acme"


def test_preferences_language_and_completeness(client: TestClient) -> None:
    register(client)
    profile = client.get("/api/career/profile").json()
    assert profile["completeness"] == 0 and profile["has_cv"] is False
    prefs = {
        "target_roles": ["Backend Engineer"],
        "locations": ["Cairo"],
        "remote_preference": "hybrid",
        "employment_types": ["full_time"],
        "salary_currency": "EGP",
    }
    updated = client.put("/api/career/preferences", json=prefs, headers=CSRF).json()
    assert updated["preferences"]["target_roles"] == ["Backend Engineer"]
    done = {i["key"] for i in updated["completeness_items"] if i["done"]}
    assert {"target_role", "location_or_remote"} <= done
    assert (
        client.put(
            "/api/career/preferences", json={"salary_currency": "egp"}, headers=CSRF
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/career/language", json={"preferred_language": "ar-EG"}, headers=CSRF
        ).status_code
        == 204
    )
    assert client.get("/api/profile").json()["preferred_language"] == "ar-EG"
    assert (
        client.put(
            "/api/career/language", json={"preferred_language": "fr"}, headers=CSRF
        ).status_code
        == 422
    )


def test_capabilities_are_reported_honestly(client: TestClient) -> None:
    register(client)
    caps = client.get("/api/capabilities").json()
    assert caps["ai"] == {"provider": "mock-v1", "generative": False}
    assert caps["speech"]["stt"]["available"] is False  # STT_PROVIDER=none in tests
    assert caps["speech"]["tts"]["provider"] == "browser"
