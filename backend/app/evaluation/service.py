"""Store evaluations for answers.

Two phases, so a live interview never waits on (or competes with) the local model:
- right after an answer: layers 1-3 (fast, deterministic); with the mock provider the
  template feedback (layer 4) is added immediately too, since it costs nothing;
- before the report is built: the model-generated layers (4 feedback, 5 AI rubric) are
  added to every evaluation that deferred them (`feedback_error == "deferred"`).
Any answer still 'pending' or 'failed' is evaluated in full when the report is built.
"""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.evaluation.models import Evaluation
from app.evaluation.pipeline import DEFERRED, METHODOLOGY_VERSION, evaluate, generate_layers
from app.interviews.models import Answer, InterviewSession, SessionQuestion
from app.llm.tasks import ai_available

logger = logging.getLogger(__name__)


def _session_of(db: Session, question: SessionQuestion) -> InterviewSession:
    session = db.get(InterviewSession, question.session_id)
    if session is None:  # impossible while the question exists (FK), but keep mypy honest
        raise LookupError("interview session not found")
    return session


def evaluate_and_store(
    db: Session,
    question: SessionQuestion,
    answer: Answer,
    include_generated: bool | None = None,
) -> Evaluation | None:
    """Evaluate one answer and save the result. Never raises: on failure the answer is
    marked 'failed' (and kept), so a problem in evaluation can't lose a candidate's work."""
    existing = db.scalar(select(Evaluation).where(Evaluation.answer_id == answer.id))
    if existing is not None:
        return existing
    if include_generated is None:
        include_generated = not ai_available()
    session = _session_of(db, question)
    try:
        result = evaluate(
            question_text=question.text,
            question_type=question.question_type,
            is_follow_up=question.kind == "follow_up",
            competencies=question.competencies,
            skills=question.skills,
            rubric_points=question.rubric_points,
            reference_answer=question.reference_answer,
            answer=answer.text,
            language=session.language,
            job_title=session.job_title,
            include_generated=include_generated,
        )
    except Exception:
        logger.exception(
            "answer evaluation failed", extra={"fields": {"answer_id": str(answer.id)}}
        )
        answer.evaluation_status = "failed"
        db.commit()
        return None
    evaluation = Evaluation(
        answer_id=answer.id,
        methodology_version=METHODOLOGY_VERSION,
        metrics=result.metrics,
        nlp=result.nlp,
        ml=result.ml,
        feedback=result.feedback,
        feedback_error=result.feedback_error,
        model_version=result.model_version,
        llm_provider=result.llm_provider,
        ai_assessment=result.ai_assessment,
        ai_provider=result.ai_provider,
    )
    db.add(evaluation)
    answer.evaluation_status = "completed"
    try:
        db.commit()
    except IntegrityError:
        # Evaluated concurrently (answer job vs report job): keep the stored one.
        db.rollback()
        return db.scalar(select(Evaluation).where(Evaluation.answer_id == answer.id))
    return evaluation


def complete_generated_layers(
    db: Session, question: SessionQuestion, evaluation: Evaluation
) -> None:
    """Add layers 4-5 to an evaluation that deferred them. Never raises."""
    if evaluation.feedback_error != DEFERRED or question.answer is None:
        return
    session = _session_of(db, question)
    try:
        feedback, error, ai, ai_provider = generate_layers(
            question_text=question.text,
            question_type=question.question_type,
            is_follow_up=question.kind == "follow_up",
            competencies=question.competencies,
            rubric_points=question.rubric_points,
            reference_answer=question.reference_answer,
            answer=question.answer.text,
            metrics=evaluation.metrics,
            nlp=evaluation.nlp,
            ml=evaluation.ml,
            language=session.language,
            job_title=session.job_title,
        )
    except Exception:
        logger.exception(
            "generated layers failed", extra={"fields": {"answer_id": str(question.answer.id)}}
        )
        feedback, error, ai, ai_provider = None, "generation failed", None, None
    evaluation.feedback = feedback
    evaluation.feedback_error = error
    evaluation.ai_assessment = ai
    evaluation.ai_provider = ai_provider
    db.commit()


def ensure_session_evaluated(db: Session, session: InterviewSession) -> dict[uuid.UUID, Evaluation]:
    """Evaluate every answered question in full (all layers).

    Returns {answer_id: Evaluation} for all answers that have one.
    """
    answer_ids = [q.answer.id for q in session.questions if q.answer is not None]
    stored = {
        e.answer_id: e
        for e in db.scalars(select(Evaluation).where(Evaluation.answer_id.in_(answer_ids)))
    }
    for question in session.questions:
        if question.answer is None:
            continue
        evaluation = stored.get(question.answer.id)
        if evaluation is None:
            evaluation = evaluate_and_store(db, question, question.answer, include_generated=True)
            if evaluation is not None:
                stored[question.answer.id] = evaluation
        if evaluation is not None and evaluation.feedback_error == DEFERRED:
            complete_generated_layers(db, question, evaluation)
    return stored


def evaluation_progress(db: Session, session: InterviewSession) -> tuple[int, int]:
    """(answers fully evaluated, answers in total) for progress indicators."""
    answer_ids = [q.answer.id for q in session.questions if q.answer is not None]
    if not answer_ids:
        return 0, 0
    done = db.scalars(
        select(Evaluation.id).where(
            Evaluation.answer_id.in_(answer_ids),
            (Evaluation.feedback_error.is_(None)) | (Evaluation.feedback_error != DEFERRED),
        )
    ).all()
    return len(done), len(answer_ids)
