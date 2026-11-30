"""Background jobs for evaluation and reports (see app/core/background.py)."""

import logging
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core import background
from app.db.session import get_sessionmaker
from app.interviews.models import Answer, InterviewSession, SessionQuestion

logger = logging.getLogger(__name__)

WAIT_FOR_ANSWER_JOBS_SECONDS = 60


def schedule_answer_evaluation(answer_id: uuid.UUID) -> None:
    background.submit(f"eval:{answer_id}", _evaluate_answer, answer_id)


def schedule_report(session_id: uuid.UUID) -> None:
    background.submit(f"report:{session_id}", _build_report, session_id)


def report_job_running(session_id: uuid.UUID) -> bool:
    return background.is_running(f"report:{session_id}")


def _evaluate_answer(answer_id: uuid.UUID) -> None:
    from app.evaluation.service import evaluate_and_store

    with get_sessionmaker()() as db:
        answer = db.get(Answer, answer_id)
        if answer is None:
            return
        question = db.get(SessionQuestion, answer.session_question_id)
        if question is not None:
            evaluate_and_store(db, question, answer)


def _build_report(session_id: uuid.UUID) -> None:
    from app.reports.service import ReportNotReady, ensure_report

    with get_sessionmaker()() as db:
        session = db.scalar(
            select(InterviewSession)
            .where(InterviewSession.id == session_id)
            .options(selectinload(InterviewSession.questions).selectinload(SessionQuestion.answer))
        )
        if session is None or session.status != "completed":
            return
        # Let answer jobs that are already running finish first (avoids duplicate work).
        keys = [f"eval:{q.answer.id}" for q in session.questions if q.answer is not None]
        deadline = time.monotonic() + WAIT_FOR_ANSWER_JOBS_SECONDS
        while any(background.is_running(k) for k in keys) and time.monotonic() < deadline:
            time.sleep(0.5)
        try:
            ensure_report(db, session)
        except ReportNotReady as exc:
            logger.info(
                "report postponed",
                extra={"fields": {"interview_id": str(session_id), "reason": str(exc)}},
            )
