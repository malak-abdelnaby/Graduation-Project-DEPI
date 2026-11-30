"""Personalised question templates, filled in from the candidate's CV and the target job.

These have no reference answer: a good answer is the candidate's own experience. Their
rubric is the STAR structure (see bank/general.yaml).
Values inserted from a CV are shortened and cleaned, and only ever displayed as text.
"""

from dataclasses import dataclass

from app.nlp.text import clean_snippet
from app.questions.bank import get_bank

# Reuse the STAR rubric defined once in the bank (gen-001), so they never drift apart.
STAR_SOURCE_QUESTION = "gen-001"

PROJECT_RUBRIC: list[dict[str, object]] = [
    {
        "id": "goal",
        "text": "the project's goal and who it was for",
        "keywords": ["goal", "purpose", "aim", "users", "problem", "built it"],
    },
    {
        "id": "decisions",
        "text": "the main decisions you made and why",
        "keywords": [
            "decided",
            "chose",
            "because",
            "trade-off",
            "tradeoff",
            "instead of",
            "decision",
            "approach",
        ],
    },
    {
        "id": "your_part",
        "text": "which parts you did yourself",
        "keywords": [
            "i built",
            "i wrote",
            "i designed",
            "i implemented",
            "my part",
            "my role",
            "i was responsible",
            "i led",
        ],
    },
    {
        "id": "reflection",
        "text": "what you would do differently today",
        "keywords": [
            "differently",
            "today i would",
            "learned",
            "learnt",
            "next time",
            "improve",
            "in hindsight",
        ],
    },
]

GAP_RUBRIC: list[dict[str, object]] = [
    {
        "id": "honest",
        "text": "an honest account of your current experience with it",
        "keywords": [
            "haven't",
            "have not",
            "i used",
            "i have used",
            "limited",
            "familiar",
            "experience with",
            "never",
            "basic",
        ],
    },
    {
        "id": "transfer",
        "text": "related skills or experience that would transfer",
        "keywords": ["similar", "related", "transfer", "comparable", "background"],
    },
    {
        "id": "plan",
        "text": "a concrete plan for getting up to speed",
        "keywords": [
            "plan",
            "documentation",
            "course",
            "tutorial",
            "practice",
            "project",
            "pair",
            "mentor",
            "first week",
            "learn",
        ],
    },
]


@dataclass(frozen=True)
class TemplateQuestion:
    template_id: str
    question_type: str
    text: str
    competencies: list[str]
    skills: list[str]
    rubric_points: list[dict[str, object]]
    reason: str
    # Values inserted into the text, so the text can be rebuilt in another language.
    params: dict[str, str] | None = None


def _star_rubric() -> list[dict[str, object]]:
    question = get_bank().questions[STAR_SOURCE_QUESTION]
    return [p.model_dump() for p in question.rubric_points]


def skill_experience(skill: str) -> TemplateQuestion:
    return TemplateQuestion(
        template_id="tpl-skill",
        question_type="behavioral",
        text=(
            f"Your CV mentions {skill}, which this role also asks for. Describe a specific "
            f"piece of work where you used {skill}: what problem were you solving, what "
            "did you do yourself, and what was the result?"
        ),
        competencies=["technical_knowledge", "ownership"],
        skills=[skill],
        rubric_points=_star_rubric(),
        reason=f"Personalised: {skill} appears in both your CV and the job requirements.",
        params={"skill": skill},
    )


def project_deep_dive(project: str) -> TemplateQuestion:
    name = clean_snippet(project, 80)
    return TemplateQuestion(
        template_id="tpl-project",
        question_type="behavioral",
        text=(
            f'Your CV lists the project "{name}". Walk me through it: what was the goal, '
            "which parts did you build yourself, what were the main decisions, and what "
            "would you do differently today?"
        ),
        competencies=["ownership", "problem_solving", "communication"],
        skills=[],
        rubric_points=list(PROJECT_RUBRIC),
        reason="Personalised: based on a project from your CV.",
        params={"project": name},
    )


def skill_gap(skill: str) -> TemplateQuestion:
    return TemplateQuestion(
        template_id="tpl-gap",
        question_type="situational",
        text=(
            f"This role asks for {skill}, which we didn't find in your CV. If you have used "
            f"it, describe how. If not, how would you get up to speed with {skill} in your "
            "first weeks, and what related experience would help?"
        ),
        competencies=["adaptability"],
        skills=[skill],
        rubric_points=list(GAP_RUBRIC),
        reason=(
            f"Personalised: the job requires {skill}, and it wasn't found in your CV. "
            "That doesn't mean you lack it."
        ),
        params={"skill": skill},
    )
