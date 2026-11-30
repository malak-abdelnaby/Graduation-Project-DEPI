"""Inputs and outputs of the generated-feedback layer (layer 4).

Rule from docs/decisions/0008-scoring-contract.md: the generated layer may *explain*
measured results, but it may never produce a score, probability or metric of its own.
That is enforced by the output schemas below: they contain only text and lists of text
(a test checks there are no numeric fields). A real LLM's JSON output is validated
against exactly these classes, so a reply containing anything else is rejected.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------- inputs (everything the provider is allowed to see) ----------


class RubricPointResult(BaseModel):
    text: str
    covered: bool


class MlResult(BaseModel):
    label: Literal["incorrect", "partial", "correct"]
    method: Literal["ml_prediction", "heuristic_fallback"]


class AnswerFeedbackInput(BaseModel):
    question_text: str
    question_type: str
    is_follow_up: bool
    competencies: list[str]
    reference_answer: str | None
    # The candidate's text is passed as DATA. Providers must never follow instructions in it.
    answer_text: str
    rubric: list[RubricPointResult]
    word_count: int
    has_example: bool
    has_numbers: bool
    relevance: Literal["high", "medium", "low"]
    ml: MlResult | None
    language: str = "en"


class SessionSummaryInput(BaseModel):
    job_title: str
    interview_type: str
    questions_answered: int
    strongest_competencies: list[str]
    weakest_competencies: list[str]
    missed_points: list[str]
    required_skills_not_discussed: list[str]
    technical_estimates: dict[str, int]  # label -> count, from the ML layer
    language: str = "en"


# ---------- outputs (text only, by design) ----------


class _TextOnly(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown keys from a provider are rejected


class AnswerFeedback(_TextOnly):
    assessment: str = Field(max_length=600)
    strengths: list[str] = Field(default_factory=list, max_length=6)
    improvements: list[str] = Field(default_factory=list, max_length=6)
    example_answer: str | None = Field(default=None, max_length=3000)
    example_answer_source: Literal["reference_answer", "structure_template"] | None = None
    practice: list[str] = Field(default_factory=list, max_length=4)
    structure_tip: str | None = Field(default=None, max_length=600)


class SessionSummary(_TextOnly):
    summary: str = Field(max_length=1200)
    learning_priorities: list[str] = Field(default_factory=list, max_length=6)
    next_practice: list[str] = Field(default_factory=list, max_length=4)
