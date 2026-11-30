"""Layer 5: AI rubric assessment with verified evidence (ADR-0012).

The local model scores an answer on fixed dimensions, 1-5, against written anchors, and
must quote the answer verbatim as evidence for every score. After validation:

- a quote that can't be found in the answer is removed, and a score without any verified
  evidence is removed (the model can't score what it can't point to);
- dimensions are de-duplicated; unknown ones are rejected by the schema.

Only a real model produces this layer. With the mock provider it is simply absent, and
the report says why.
"""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.llm.languages import get_language
from app.llm.safety import fence, quote_in_source
from app.llm.tasks import Task, TaskResult, run_task

Dimension = Literal[
    "technical_knowledge",
    "technical_accuracy",
    "communication",
    "clarity",
    "relevance",
    "problem_solving",
    "completeness",
    "structure",
    "role_suitability",
]
DIMENSIONS: tuple[str, ...] = Dimension.__args__  # type: ignore[attr-defined]

ANCHORS = (
    "Scoring anchors for every dimension: 1 = missing or incorrect; 2 = weak, major gaps; "
    "3 = adequate, some gaps; 4 = strong, minor gaps; 5 = excellent, specific and complete.\n"
    "Dimensions: technical_knowledge (understanding of the concepts asked), "
    "technical_accuracy (are the technical statements correct), communication (easy to "
    "follow for an interviewer), clarity (precise wording, no rambling), relevance (answers "
    "the question asked), problem_solving (reasoning, trade-offs, approach), completeness "
    "(covers what a strong answer covers), structure (logical order; STAR for behavioural "
    "questions), role_suitability (shows what the role needs). Only score dimensions that "
    "apply to this question; technical dimensions don't apply to purely behavioural or HR "
    "questions."
)


class DimensionScore(BaseModel):
    dimension: Dimension
    score: int = Field(ge=1, le=5)
    evidence: str = Field(max_length=300, description="verbatim quote from the answer")
    justification: str = Field(max_length=300)


class AnswerAssessmentOut(BaseModel):
    verdict: Literal["correct", "partially_correct", "incorrect", "not_applicable"]
    scores: list[DimensionScore] = Field(max_length=9)
    strengths: list[str] = Field(default_factory=list, max_length=3)
    weaknesses: list[str] = Field(default_factory=list, max_length=3)
    missing_points: list[str] = Field(default_factory=list, max_length=4)
    improved_answer: str = Field(default="", max_length=1800)
    skill_gaps: list[str] = Field(default_factory=list, max_length=4)


@dataclass
class AssessmentInput:
    language: str
    job_title: str
    question: str
    question_type: str
    rubric: list[str]
    reference_answer: str | None
    answer: str


def _verify(data: AssessmentInput, out: AnswerAssessmentOut) -> AnswerAssessmentOut:
    seen: set[str] = set()
    kept: list[DimensionScore] = []
    for s in out.scores:
        if s.dimension in seen or not quote_in_source(s.evidence, data.answer):
            continue
        seen.add(s.dimension)
        kept.append(s)
    return out.model_copy(update={"scores": kept})


def _build(d: AssessmentInput) -> str:
    context = {
        "job": d.job_title,
        "question": d.question,
        "question_type": d.question_type,
        "what_a_strong_answer_covers": d.rubric,
        "reference_answer": d.reference_answer,
    }
    return (
        f"{ANCHORS}\n\nInterview question (trusted):\n{json.dumps(context, ensure_ascii=False)}\n\n"
        f"Candidate's answer:\n{fence('answer', d.answer, 6000)}"
    )


ANSWER_ASSESSMENT: Task[AssessmentInput, AnswerAssessmentOut] = Task(
    name="answer_assessment",
    instructions=(
        "You are a fair, rigorous interview assessor. Assess ONE answer with the rubric. "
        "For every score, copy a short verbatim quote from the answer as evidence (exact "
        "words, no paraphrase, no translation, no spelling or dialect corrections: keep the "
        "candidate's own words even when you write everything else in another language or "
        "register). Judge only what was said, never the person: no guesses about "
        "personality, confidence, emotions or background. Never penalise dialect (e.g. "
        "Egyptian Arabic), informal register, accent, non-native grammar or mixing English "
        "technical terms into Arabic: communication and clarity are about whether the ideas "
        "are understandable and well organised. verdict: technical correctness for "
        "technical questions, not_applicable otherwise. improved_answer: a better version of "
        "the candidate's answer that keeps their true facts and adds what is missing. "
        "skill_gaps: up to 4 short skill or topic names (1-4 words each, e.g. 'Database indexing', "
        "'System design') that the answer shows need work."
    ),
    output=AnswerAssessmentOut,
    build=_build,
    verify=_verify,
    temperature=0.1,
)


def assess_answer(data: AssessmentInput) -> TaskResult[AnswerAssessmentOut]:
    return run_task(
        ANSWER_ASSESSMENT, data, language_instruction=get_language(data.language).instruction
    )
