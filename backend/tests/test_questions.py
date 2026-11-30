"""Question bank validity, rubric coverage, selection rules and follow-ups (no database)."""

import itertools

import pytest

from app.evaluation.rubric import rubric_coverage
from app.jobs.analysis import get_roles
from app.questions.bank import get_bank
from app.questions.follow_up import plan_follow_up
from app.questions.selection import SelectionContext, select_questions

ROLE_KEYS = list(get_roles())


def test_bank_is_valid_and_reasonably_sized() -> None:
    bank = get_bank()
    assert len(bank.questions) >= 60
    assert bank.version.startswith("bank-")
    for question in bank.questions.values():
        if question.type == "technical":
            assert question.reference_answer, question.id
        for point in question.rubric_points:
            assert all(isinstance(k, str) and k == k.lower() for k in point.keywords), question.id


def test_rubric_keywords_match_at_word_starts_only() -> None:
    points = [
        {"id": "a", "text": "stem", "keywords": ["invalidat"]},
        {"id": "b", "text": "short", "keywords": ["em"]},
        {"id": "c", "text": "phrase", "keywords": ["all or nothing"]},
    ]
    result = rubric_coverage("Cache invalidation is hard; it is ALL OR NOTHING for them.", points)
    assert [p.covered for p in result.points] == [True, False, True]
    assert result.ratio == pytest.approx(2 / 3)


def _context(**overrides: object) -> SelectionContext:
    base = dict(
        session_seed="seed-1",
        interview_type="mixed",
        num_questions=5,
        role_key="backend_engineer",
        seniority="mid",
        required_skills=["Python", "PostgreSQL", "SQL"],
        preferred_skills=["Docker"],
        mentioned_skills=[],
        cv_skills=["Python", "Docker"],
        cv_projects=["Budget Tracker"],
    )
    base.update(overrides)
    return SelectionContext(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("role", "interview_type", "seniority", "n"),
    list(
        itertools.product(
            ROLE_KEYS, ["technical", "behavioral", "mixed"], ["intern", "senior", None], [3, 10]
        )
    ),
)
def test_every_configuration_gets_enough_distinct_questions(
    role: str, interview_type: str, seniority: str | None, n: int
) -> None:
    chosen = select_questions(
        _context(role_key=role, interview_type=interview_type, seniority=seniority, num_questions=n)
    )
    assert len(chosen) == n
    ids = [c.bank.id if c.bank else c.template.template_id for c in chosen]  # type: ignore[union-attr]
    assert len(set(ids)) == n
    assert all(c.reason for c in chosen)


def test_technical_interviews_only_contain_technical_questions() -> None:
    chosen = select_questions(_context(interview_type="technical", num_questions=6))
    assert all(c.bank and c.bank.type in {"technical", "problem_solving"} for c in chosen)


def test_selection_is_deterministic_per_session_and_explains_itself() -> None:
    first = select_questions(_context())
    again = select_questions(_context())
    assert [c.reason for c in first] == [c.reason for c in again]
    top_bank = next(c for c in first if c.bank)
    assert "required skill" in top_bank.reason or "role" in top_bank.reason


def test_recent_questions_are_ranked_lower() -> None:
    first = [c.bank.id for c in select_questions(_context(interview_type="technical")) if c.bank]
    later = select_questions(_context(interview_type="technical", recent_question_ids=set(first)))
    assert not set(first) & {c.bank.id for c in later if c.bank}


def test_behavioural_interviews_include_personalised_questions() -> None:
    chosen = select_questions(_context(interview_type="behavioral"))
    templates = [c.template for c in chosen if c.template]
    assert templates[0].template_id == "tpl-skill"
    assert "Python" in templates[0].text
    assert templates[1].template_id == "tpl-project"
    assert "Budget Tracker" in templates[1].text


def test_no_gap_question_without_cv_data() -> None:
    chosen = select_questions(_context(interview_type="behavioral", cv_skills=[], cv_projects=[]))
    assert all(c.template is None for c in chosen)


def test_follow_up_asks_about_a_missing_point_only_when_coverage_is_low() -> None:
    question = get_bank().questions["be-001"]
    rubric = [p.model_dump() for p in question.rubric_points]
    weak = plan_follow_up("An index makes queries faster.", rubric)
    assert weak is not None
    assert "could you also cover" in weak.text.lower()
    assert weak.rubric_point["id"] != "purpose"  # it asks about something not yet covered

    strong = (
        "An index is a sorted b-tree so lookups avoid a full table scan, but every "
        "insert and update must maintain it, and it uses extra disk storage."
    )
    assert plan_follow_up(strong, rubric) is None
