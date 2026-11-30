"""Progress across interviews: GET /api/progress.

Built only from the saved, frozen session reports, so the dashboard shows exactly what the
reports showed. Comparability rules (docs/SCORING_AND_FEEDBACK.md section 7):

- key-point coverage and competency trends include reports whose coverage formula is the
  same as today's (eval-1 and eval-2 compute layer 1 identically for English answers);
  others are counted in `excluded_sessions` and never plotted against them;
- the AI-score trend includes only reports scored by the CURRENT model (like with like);
- sessions whose report is still being built are counted in `pending_reports` (and their
  report job is started); this endpoint never waits for a model;
- the ML trend includes only sessions whose technical answers were ALL scored by the
  currently loaded model version (heuristic fallbacks and older models are left out);
- competency averages weight each session by its number of questions in that competency.
"""

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.auth.models import User
from app.evaluation.jobs import report_job_running, schedule_report
from app.evaluation.models import SessionReport
from app.evaluation.pipeline import METHODOLOGY_VERSION
from app.interviews.models import InterviewSession, SessionQuestion
from app.llm.provider import get_llm_provider
from app.ml.inference import get_correctness_service

MAX_SESSIONS = 100
COVERAGE_COMPATIBLE = {"eval-1", METHODOLOGY_VERSION}


class TrendPoint(BaseModel):
    interview_id: uuid.UUID
    date: datetime
    job_title: str
    interview_type: str
    value: float


class CompetencyProgress(BaseModel):
    key: str
    label: str
    sessions: int
    questions: int
    average: float  # mean key-point coverage across comparable sessions (layer 1)
    latest: float | None  # coverage in the most recent comparable session that had it


class ProgressOut(BaseModel):
    methodology_version: str
    model_version: str | None
    counts: dict[str, int]  # interviews by status
    completed: int
    excluded_sessions: int  # completed with an older methodology: not plotted
    pending_reports: int = 0  # completed, report still being built
    coverage_trend: list[TrendPoint]  # layer 1: key points covered per session
    ml_trend: list[TrendPoint]  # layer 3: mean expected correctness of technical answers
    ai_trend: list[TrendPoint] = []  # layer 5: AI rubric overall (0-100), current model only
    ai_dimensions: list[dict[str, Any]] = []  # layer 5: latest score per dimension
    competencies: list[CompetencyProgress]


def _ml_value(content: dict[str, Any], model_version: str | None) -> float | None:
    values = []
    for question in content["questions"]:
        ml = (question.get("evaluation") or {}).get("ml")
        if not ml:
            continue
        if ml["method"] != "ml_prediction" or ml["model_version"] != model_version:
            return None  # mixed or older scoring: not comparable
        values.append(ml["expected_correctness"])
    return round(sum(values) / len(values), 4) if values else None


def get_progress(db: Session, user: User) -> ProgressOut:
    counts = dict(
        db.execute(
            select(InterviewSession.status, func.count())
            .where(InterviewSession.user_id == user.id)
            .group_by(InterviewSession.status)
        ).all()
    )
    sessions = db.scalars(
        select(InterviewSession)
        .where(InterviewSession.user_id == user.id, InterviewSession.status == "completed")
        .options(selectinload(InterviewSession.questions).selectinload(SessionQuestion.answer))
        .order_by(InterviewSession.ended_at.desc())
        .limit(MAX_SESSIONS)
    ).all()

    status = get_correctness_service().status()
    model_version = status["version"] if status["status"] == "loaded" else None
    coverage_trend: list[TrendPoint] = []
    ml_trend: list[TrendPoint] = []
    excluded = 0
    pending = 0
    provider_name = get_llm_provider().name
    ai_trend: list[TrendPoint] = []
    latest_dimensions: dict[str, dict[str, Any]] = {}
    reports = {
        r.session_id: r
        for r in db.scalars(
            select(SessionReport).where(SessionReport.session_id.in_([s.id for s in sessions]))
        )
    }
    totals: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"weighted": 0.0, "questions": 0, "sessions": 0, "latest": None, "label": ""}
    )

    for session in reversed(sessions):  # oldest first, so "latest" ends up most recent
        report = reports.get(session.id)
        if report is None:
            pending += 1
            if not report_job_running(session.id):
                schedule_report(session.id)
            continue
        if report.methodology_version not in COVERAGE_COMPATIBLE:
            excluded += 1
            continue
        content = report.content
        when = session.ended_at or report.created_at
        common = {
            "interview_id": session.id,
            "date": when,
            "job_title": session.job_title,
            "interview_type": session.interview_type,
        }
        coverage = content["overview"]["rubric_coverage"]
        if coverage is not None:
            coverage_trend.append(TrendPoint(**common, value=coverage))
        ml_value = _ml_value(content, model_version)
        if ml_value is not None:
            ml_trend.append(TrendPoint(**common, value=ml_value))
        ai = content.get("ai_scores") or {}
        if ai.get("overall") is not None and provider_name in (ai.get("provider") or ""):
            ai_trend.append(TrendPoint(**common, value=float(ai["overall"])))
            for dim in ai.get("dimensions", []):
                latest_dimensions[dim["key"]] = {
                    "key": dim["key"],
                    "score": dim["score"],
                    "date": when.isoformat(),
                }
        for comp in content["competencies"]:
            entry = totals[comp["key"]]
            entry["label"] = comp["label"]
            entry["weighted"] += comp["rubric_coverage"] * comp["questions"]
            entry["questions"] += comp["questions"]
            entry["sessions"] += 1
            entry["latest"] = comp["rubric_coverage"]

    competencies = sorted(
        (
            CompetencyProgress(
                key=key,
                label=e["label"],
                sessions=e["sessions"],
                questions=e["questions"],
                average=round(e["weighted"] / e["questions"], 4),
                latest=e["latest"],
            )
            for key, e in totals.items()
            if e["questions"]
        ),
        key=lambda c: (-c.average, c.label),
    )
    return ProgressOut(
        methodology_version=METHODOLOGY_VERSION,
        model_version=model_version,
        counts={s: counts.get(s, 0) for s in ("draft", "in_progress", "completed", "abandoned")},
        completed=len(sessions),
        excluded_sessions=excluded,
        pending_reports=pending,
        coverage_trend=coverage_trend,
        ml_trend=ml_trend,
        ai_trend=ai_trend,
        ai_dimensions=sorted(latest_dimensions.values(), key=lambda d: -d["score"]),
        competencies=competencies,
    )
