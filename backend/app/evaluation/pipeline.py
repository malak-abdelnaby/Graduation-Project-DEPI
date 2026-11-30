"""Evaluate one answer through the four layers of the scoring contract.

    layer 1  metrics   deterministic rules: words, rubric keyword coverage, evidence markers
    layer 2  nlp       semantic relevance (MiniLM), similarity to the reference, skills
    layer 3  ml        trained answer-correctness model, only when a reference answer exists
    layer 4  feedback  generated text from the LLM provider, built FROM layers 1-3
    layer 5  ai        rubric scores with verified evidence, only from a real model (ADR-0012)

Language awareness (ADR-0011): rubric keywords and the ML model are English-only, so for
answers in other languages those layers are marked not applicable instead of producing
misleading numbers, and relevance uses the multilingual embedding model.

Every number here is defined in docs/SCORING_AND_FEEDBACK.md. Changing a formula or
threshold means bumping METHODOLOGY_VERSION, so reports made with different methods are
never compared as if they were the same.
"""

import logging
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.evaluation.ai_assessment import AssessmentInput, assess_answer
from app.evaluation.rubric import rubric_coverage
from app.llm.languages import is_english
from app.llm.provider import ProviderError, call_provider, get_llm_provider
from app.llm.schemas import AnswerFeedback, AnswerFeedbackInput, MlResult, RubricPointResult
from app.llm.tasks import ai_available
from app.ml.embeddings import embed, embed_multilingual
from app.ml.features import tokens
from app.ml.inference import get_correctness_service
from app.nlp.skills import get_catalog

logger = logging.getLogger(__name__)

METHODOLOGY_VERSION = "eval-2"

# Thresholds on answer-question embedding similarity. Chosen by hand from inspecting
# examples; NOT calibrated against human judgements, so the level is shown as a heuristic.
RELEVANCE_HIGH = 0.5
RELEVANCE_MEDIUM = 0.3

_EXAMPLE_MARKERS = re.compile(
    r"\b(for example|for instance|e\.g\.|such as|when i|in my (?:last|previous|current)|"
    r"at my (?:last|previous|current)|once,? i|on one project|in one project)\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.!?]+(?:\s|$)")


@dataclass(frozen=True)
class EvaluationResult:
    metrics: dict[str, Any]
    nlp: dict[str, Any]
    ml: dict[str, Any] | None
    feedback: dict[str, Any] | None
    feedback_error: str | None
    model_version: str | None
    llm_provider: str
    ai_assessment: dict[str, Any] | None = None
    ai_provider: str | None = None


def compute_metrics(
    answer: str, rubric_points: list[dict[str, Any]], language: str = "en"
) -> dict[str, Any]:
    words = tokens(answer) if is_english(language) else re.findall(r"\w+", answer)
    base = {
        "word_count": len(words),
        "sentence_count": max(len(_SENTENCE_END.findall(answer.strip())), 1 if words else 0),
        "has_example": bool(_EXAMPLE_MARKERS.search(answer)),
        "has_numbers": bool(re.search(r"\d", answer)),
    }
    if not is_english(language):
        # Keyword checks would wrongly report 0% for a good non-English answer.
        return {
            **base,
            "rubric": {
                "applicable": False,
                "covered": 0,
                "total": len(rubric_points),
                "ratio": None,
                "points": [],
            },
        }
    coverage = rubric_coverage(answer, rubric_points)
    return {
        **base,
        "rubric": {
            "applicable": True,
            "covered": coverage.covered_count,
            "total": len(coverage.points),
            "ratio": round(coverage.ratio, 4),
            "points": [
                {
                    "id": p.id,
                    "text": p.text,
                    "covered": p.covered,
                    "matched_keyword": p.matched_keyword,
                }
                for p in coverage.points
            ],
        },
    }


def relevance_level(similarity: float) -> str:
    if similarity >= RELEVANCE_HIGH:
        return "high"
    return "medium" if similarity >= RELEVANCE_MEDIUM else "low"


def compute_nlp(
    question: str,
    answer: str,
    reference: str | None,
    question_skills: list[str],
    language: str = "en",
) -> dict[str, Any]:
    texts = [question, answer] + ([reference] if reference else [])
    english = is_english(language)
    vectors = embed(texts) if english else embed_multilingual(texts)
    to_question = float(np.dot(vectors[1], vectors[0]))
    to_reference = float(np.dot(vectors[1], vectors[2])) if reference else None
    mentioned = get_catalog().find(answer)
    return {
        "relevance_to_question": {
            "similarity": round(to_question, 4),
            "level": relevance_level(to_question),
        },
        "similarity_to_reference": round(to_reference, 4) if to_reference is not None else None,
        "skills_mentioned": mentioned,
        "question_skills_mentioned": [s for s in question_skills if s in mentioned],
        "embedding_model": "english" if english else "multilingual",
    }


def evaluate(
    *,
    question_text: str,
    question_type: str,
    is_follow_up: bool,
    competencies: list[str],
    skills: list[str],
    rubric_points: list[dict[str, Any]],
    reference_answer: str | None,
    answer: str,
    language: str = "en",
    job_title: str = "",
    include_generated: bool = True,
) -> EvaluationResult:
    """Run every layer. include_generated=False defers layers 4-5 (model-generated) so a
    live interview never competes with evaluation for the local model."""
    metrics = compute_metrics(answer, rubric_points, language)
    nlp = compute_nlp(question_text, answer, reference_answer, skills, language)

    ml: dict[str, Any] | None = None
    model_version = None
    # The model only applies where there is a reference answer, and only to English text.
    if reference_answer and is_english(language):
        prediction = get_correctness_service().predict(question_text, reference_answer, answer)
        model_version = prediction.model_version
        ml = {
            "label": prediction.label,
            "probabilities": prediction.probabilities,
            "expected_correctness": prediction.expected_correctness,
            "method": prediction.method,
            "model_version": prediction.model_version,
        }

    provider = get_llm_provider()
    if not include_generated:
        return EvaluationResult(
            metrics=metrics,
            nlp=nlp,
            ml=ml,
            feedback=None,
            feedback_error=DEFERRED,
            model_version=model_version,
            llm_provider=provider.name,
        )
    feedback, feedback_error, ai, ai_provider = generate_layers(
        question_text=question_text,
        question_type=question_type,
        is_follow_up=is_follow_up,
        competencies=competencies,
        reference_answer=reference_answer,
        answer=answer,
        metrics=metrics,
        nlp=nlp,
        ml=ml,
        language=language,
        job_title=job_title,
        rubric_points=rubric_points,
    )
    return EvaluationResult(
        metrics=metrics,
        nlp=nlp,
        ml=ml,
        feedback=feedback,
        feedback_error=feedback_error,
        model_version=model_version,
        llm_provider=provider.name,
        ai_assessment=ai,
        ai_provider=ai_provider,
    )


DEFERRED = "deferred"  # feedback_error value: generated layers will be added later


def generate_layers(
    *,
    question_text: str,
    question_type: str,
    is_follow_up: bool,
    competencies: list[str],
    rubric_points: list[dict[str, Any]],
    reference_answer: str | None,
    answer: str,
    metrics: dict[str, Any],
    nlp: dict[str, Any],
    ml: dict[str, Any] | None,
    language: str,
    job_title: str,
) -> tuple[dict[str, Any] | None, str | None, dict[str, Any] | None, str | None]:
    """Layers 4 (feedback text) and 5 (AI rubric assessment). Never raises."""
    provider = get_llm_provider()
    feedback_input = AnswerFeedbackInput(
        question_text=question_text,
        question_type=question_type,
        is_follow_up=is_follow_up,
        competencies=competencies,
        reference_answer=reference_answer,
        answer_text=answer,
        rubric=[
            RubricPointResult(text=p["text"], covered=p["covered"])
            for p in metrics["rubric"]["points"]
        ],
        word_count=metrics["word_count"],
        has_example=metrics["has_example"],
        has_numbers=metrics["has_numbers"],
        relevance=nlp["relevance_to_question"]["level"],
        ml=MlResult(label=ml["label"], method=ml["method"]) if ml else None,
        language=language,
    )
    feedback: dict[str, Any] | None = None
    feedback_error: str | None = None
    try:
        feedback = call_provider(
            lambda: provider.write_answer_feedback(feedback_input), AnswerFeedback
        ).model_dump()
    except ProviderError as exc:
        # The measured layers are still stored; only the generated text is missing.
        feedback_error = str(exc)

    ai: dict[str, Any] | None = None
    ai_provider: str | None = None
    if ai_available():
        result = assess_answer(
            AssessmentInput(
                language=language,
                job_title=job_title,
                question=question_text,
                question_type=question_type,
                rubric=[p["text"] for p in rubric_points],
                reference_answer=reference_answer,
                answer=answer,
            )
        )
        if result.value is not None and result.source == "ai":
            ai = result.value.model_dump()
            ai_provider = result.provider
    return feedback, feedback_error, ai, ai_provider
