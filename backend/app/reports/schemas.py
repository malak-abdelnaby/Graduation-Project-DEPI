"""The shape of a session report. Every numeric field is named after the layer it comes from."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class CompetencySummary(BaseModel):
    key: str
    label: str
    questions: int
    # Layer 1: mean rubric keyword coverage (0-1) of this competency's main questions,
    # counting points covered in a follow-up answer.
    rubric_coverage: float


class Overview(BaseModel):
    main_questions_answered: int
    follow_ups_answered: int
    rubric_coverage: float | None  # layer 1, mean over main questions
    technical_estimates: dict[str, int]  # layer 3: label -> number of answers
    ml_method: Literal["ml_prediction", "heuristic_fallback"] | None


class JobRequirements(BaseModel):
    addressed: list[str]  # required skills mentioned in at least one answer (NLP layer)
    not_discussed: list[str]


class QuestionReport(BaseModel):
    question_id: uuid.UUID
    number: int
    kind: Literal["main", "follow_up"]
    parent_id: uuid.UUID | None
    question_type: str
    text: str
    competencies: list[str]
    answer: str
    reference_answer: str | None
    # Rubric coverage after counting a follow-up answer (main questions only).
    final_rubric_coverage: float | None
    evaluation: dict[str, Any] | None  # metrics, nlp, ml, feedback, ai_assessment
    evaluation_status: Literal["pending", "completed", "failed"]
    input_mode: str = "text"
    audio_metrics: dict[str, Any] | None = None  # audio observation layer (voice answers)


class Methodology(BaseModel):
    methodology_version: str
    bank_version: str | None
    model_versions: list[str]
    llm_provider: str
    limitations: list[str]


class DimensionEvidence(BaseModel):
    question_number: int
    quote: str


class DimensionScoreSummary(BaseModel):
    key: str
    score: int  # 0-100, rounded to 5: mean of 1-5 rubric scores (layer 5)
    answers: int
    evidence: list[DimensionEvidence]


class AiScores(BaseModel):
    available: bool
    provider: str | None
    overall: int | None  # mean of the dimension scores, 0-100 rounded to 5 (layer 5)
    dimensions: list[DimensionScoreSummary]
    reason_unavailable: str | None = None


class VoiceSummary(BaseModel):
    """Audio observations (measured), averaged over voice answers."""

    answers: int
    words_per_minute: float | None
    pace: dict[str, int]  # slow/typical/fast -> number of answers
    fillers_per_100_words: float | None
    long_pauses: int
    repeated_phrases: list[str]


class SkillGap(BaseModel):
    skill: str
    source: Literal["job_requirement_not_discussed", "ai_assessment", "weak_competency"]


class Readiness(BaseModel):
    level: Literal["not_ready", "developing", "ready", "strong"]
    basis: Literal["ai_rubric", "measured"]


class Comparison(BaseModel):
    previous_interview_id: uuid.UUID
    previous_date: datetime
    metric: Literal["ai_overall", "rubric_coverage"]
    previous: float
    current: float
    delta: float


class ReportContent(BaseModel):
    job_title: str
    interview_type: str
    mode: str = "text"
    language: str = "en"
    ended_reason: str | None = None
    overview: Overview
    competencies: list[CompetencySummary]
    strongest: list[str]
    weakest: list[str]
    recurring_gaps: list[str]
    job_requirements: JobRequirements
    summary: dict[str, Any] | None  # layer 4 SessionSummary, or None if the provider failed
    summary_source: str
    questions: list[QuestionReport]
    methodology: Methodology
    # Platform v2 (absent in reports frozen before eval-2)
    ai_scores: AiScores | None = None
    voice: VoiceSummary | None = None
    skill_gaps: list[SkillGap] = []
    resources: list[dict[str, Any]] = []  # from the curated learning catalogue only
    practice_exercises: list[str] = []
    readiness: Readiness | None = None
    comparison: Comparison | None = None
    incorrect_answers: list[int] = []  # question numbers (ML label or AI verdict)
    incomplete_answers: list[int] = []


class ReportOut(BaseModel):
    interview_id: uuid.UUID
    created_at: datetime
    methodology_version: str
    content: ReportContent
