"""Build and store the report for a completed interview.

Every number in a report is an aggregate of ONE measure from ONE layer (for example the
mean rubric coverage of a competency's questions, or the mean AI rubric score of a
dimension). Layers are never blended (ADR-0008, ADR-0012). The report is saved when
first built, so it stays exactly the same later, even if the code changes.

Building a report can call the local model (generated layers), so it runs as a background
job; the endpoint answers 202 with progress until it is ready.
"""

import logging
import uuid
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.errors import AppError
from app.evaluation.jobs import report_job_running, schedule_report
from app.evaluation.models import Evaluation, SessionReport
from app.evaluation.pipeline import METHODOLOGY_VERSION
from app.evaluation.service import ensure_session_evaluated, evaluation_progress
from app.interviews.models import InterviewSession, SessionQuestion
from app.interviews.service import load_session
from app.learning.catalog import get_learning_catalog
from app.llm.provider import ProviderError, call_provider, get_llm_provider
from app.llm.schemas import SessionSummary, SessionSummaryInput
from app.nlp.skills import get_catalog
from app.questions.competencies import COMPETENCIES
from app.reports.schemas import (
    AiScores,
    Comparison,
    CompetencySummary,
    DimensionEvidence,
    DimensionScoreSummary,
    JobRequirements,
    Methodology,
    Overview,
    QuestionReport,
    Readiness,
    ReportContent,
    ReportOut,
    SkillGap,
    VoiceSummary,
)

logger = logging.getLogger(__name__)

MAX_REPORT_ATTEMPTS = 3  # after this many failed evaluation rounds, report what we have


class ReportNotReady(Exception):
    """Evaluations are still missing; the report will be built on a later attempt."""


STRONG_THRESHOLD = 0.6  # mean rubric coverage at or above this counts as a strength
WEAK_THRESHOLD = 0.5  # below this counts as an area to improve

BASE_LIMITATIONS = [
    "Rubric coverage is a keyword check: it can miss points you made in your own words, "
    "and it can't tell whether what you said is correct. It only runs on English answers.",
    "The ML estimate compares technical answers with one reference answer. It was trained "
    "on school-science answers, not interviews, and is right about half the time on new "
    "questions (macro-F1 0.53). Use it as a hint, not a grade.",
    "Relevance levels come from hand-chosen thresholds on semantic similarity and are "
    "not calibrated against human judgement.",
    "Intervo is a practice tool. Nothing in this report predicts a hiring decision.",
]
MOCK_LIMITATION = (
    "Written feedback is produced from templates by a mock provider. No AI model wrote it."
)
AI_LIMITATION = (
    "AI rubric scores come from a local language model. Each score is backed by a quote from "
    "your answer, but the judgement is the model's and can be wrong; small models are less "
    "reliable than human interviewers."
)
VOICE_LIMITATION = (
    "Audio observations (pace, filler words, pauses) are measured from the transcript and "
    "timing. Speech recognition can drop hesitation sounds, so filler counts are a lower "
    "bound. Nothing about personality, emotion or confidence is inferred from your voice."
)


def _rubric_applicable(evaluation: Evaluation) -> bool:
    return evaluation.metrics.get("rubric", {}).get("applicable", True)


def _covered_ids(evaluation: Evaluation) -> set[str]:
    return {p["id"] for p in evaluation.metrics["rubric"].get("points", []) if p["covered"]}


def _final_coverage(
    evaluation: Evaluation, follow_up_evals: list[tuple[SessionQuestion, Evaluation]]
) -> float | None:
    """Rubric coverage of a main question, counting points covered in its follow-ups."""
    if not _rubric_applicable(evaluation):
        return None
    points = evaluation.metrics["rubric"]["points"]
    covered = _covered_ids(evaluation)
    for _, fu_eval in follow_up_evals:
        if _rubric_applicable(fu_eval):
            covered |= _covered_ids(fu_eval)
    total = len(points)
    return round(len(covered & {p["id"] for p in points}) / total, 4) if total else 0.0


def _to_100(mean_1_to_5: float) -> int:
    """1-5 rubric mean → 0-100, rounded to the nearest 5 (no false precision)."""
    return int(round(((mean_1_to_5 - 1) / 4) * 100 / 5) * 5)


def _readiness(ai_overall: int | None, coverage: float | None) -> Readiness | None:
    if ai_overall is not None:
        level = (
            "strong"
            if ai_overall >= 80
            else "ready"
            if ai_overall >= 65
            else "developing"
            if ai_overall >= 45
            else "not_ready"
        )
        return Readiness(level=level, basis="ai_rubric")  # type: ignore[arg-type]
    if coverage is not None:
        level = (
            "strong"
            if coverage >= 0.75
            else "ready"
            if coverage >= 0.6
            else "developing"
            if coverage >= 0.4
            else "not_ready"
        )
        return Readiness(level=level, basis="measured")  # type: ignore[arg-type]
    return None


def _voice_summary(session: InterviewSession) -> VoiceSummary | None:
    metrics = [
        q.answer.audio_metrics for q in session.questions if q.answer and q.answer.audio_metrics
    ]
    if not metrics:
        return None
    wpm = [m["words_per_minute"] for m in metrics if m.get("words_per_minute")]
    fillers = [m["fillers_per_100_words"] for m in metrics if m.get("word_count")]
    phrases = Counter(p for m in metrics for p in m.get("repeated_phrases", []))
    return VoiceSummary(
        answers=len(metrics),
        words_per_minute=round(sum(wpm) / len(wpm), 1) if wpm else None,
        pace=dict(Counter(m.get("pace", "typical") for m in metrics)),
        fillers_per_100_words=round(sum(fillers) / len(fillers), 1) if fillers else None,
        long_pauses=sum(m.get("long_pauses", 0) for m in metrics),
        repeated_phrases=[p for p, _ in phrases.most_common(5)],
    )


def build_report(
    session: InterviewSession, evaluations: dict[uuid.UUID, Evaluation]
) -> ReportContent:
    by_parent: dict[uuid.UUID, list[tuple[SessionQuestion, Evaluation]]] = defaultdict(list)
    for q in session.questions:
        if q.kind == "follow_up" and q.answer and q.answer.id in evaluations and q.parent_id:
            by_parent[q.parent_id].append((q, evaluations[q.answer.id]))

    question_reports: list[QuestionReport] = []
    competency_scores: dict[str, list[float]] = defaultdict(list)
    main_coverages: list[float] = []
    main_answered = 0
    estimates: Counter[str] = Counter()
    ml_methods: set[str] = set()
    model_versions: set[str] = set()
    missed: Counter[str] = Counter()
    mentioned_skills: set[str] = set()
    llm_providers: set[str] = set()
    dimension_scores: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    ai_providers: set[str] = set()
    ai_gaps: Counter[str] = Counter()
    incorrect: list[int] = []
    incomplete: list[int] = []

    for number, q in enumerate(session.questions, start=1):
        if q.answer is None:
            continue
        evaluation = evaluations.get(q.answer.id)
        final = None
        if q.kind == "main":
            main_answered += 1
        if evaluation is not None:
            llm_providers.add(evaluation.llm_provider)
            mentioned_skills.update(evaluation.nlp.get("skills_mentioned", []))
            if q.kind == "main":
                final = _final_coverage(evaluation, by_parent.get(q.id, []))
                if final is not None:
                    main_coverages.append(final)
                    for competency in q.competencies:
                        competency_scores[competency].append(final)
                    covered_later = set().union(
                        *(
                            _covered_ids(e)
                            for _, e in by_parent.get(q.id, [])
                            if _rubric_applicable(e)
                        )
                    )
                    for point in evaluation.metrics["rubric"]["points"]:
                        if not point["covered"] and point["id"] not in covered_later:
                            missed[point["text"]] += 1
                    if final < 0.5:
                        incomplete.append(number)
            if evaluation.ml:
                estimates[evaluation.ml["label"]] += 1
                ml_methods.add(evaluation.ml["method"])
                model_versions.add(evaluation.ml["model_version"])
                if evaluation.ml["label"] == "incorrect":
                    incorrect.append(number)
            ai = evaluation.ai_assessment
            if ai:
                ai_providers.add(evaluation.ai_provider or "ai")
                for s in ai.get("scores", []):
                    dimension_scores[s["dimension"]].append((s["score"], number, s["evidence"]))
                for gap in ai.get("skill_gaps", []):
                    ai_gaps[gap] += 1
                if ai.get("verdict") == "incorrect" and number not in incorrect:
                    incorrect.append(number)
                if ai.get("verdict") == "partially_correct" and number not in incomplete:
                    incomplete.append(number)
        question_reports.append(
            QuestionReport(
                question_id=q.id,
                number=number,
                kind=q.kind,  # type: ignore[arg-type]
                parent_id=q.parent_id,
                question_type=q.question_type,
                text=q.text,
                competencies=q.competencies,
                answer=q.answer.text,
                reference_answer=q.reference_answer,
                final_rubric_coverage=final,
                evaluation=None
                if evaluation is None
                else {
                    "methodology_version": evaluation.methodology_version,
                    "metrics": evaluation.metrics,
                    "nlp": evaluation.nlp,
                    "ml": evaluation.ml,
                    "feedback": evaluation.feedback,
                    "feedback_error": evaluation.feedback_error,
                    "llm_provider": evaluation.llm_provider,
                    "ai_assessment": evaluation.ai_assessment,
                    "ai_provider": evaluation.ai_provider,
                },
                evaluation_status=q.answer.evaluation_status,  # type: ignore[arg-type]
                input_mode=q.answer.input_mode,
                audio_metrics=q.answer.audio_metrics,
            )
        )

    competencies = sorted(
        (
            CompetencySummary(
                key=k,
                label=COMPETENCIES.get(k, k),
                questions=len(v),
                rubric_coverage=round(sum(v) / len(v), 4),
            )
            for k, v in competency_scores.items()
        ),
        key=lambda c: (-c.rubric_coverage, c.label),
    )
    strongest = [c.label for c in competencies if c.rubric_coverage >= STRONG_THRESHOLD][:2]
    weakest = [c.label for c in reversed(competencies) if c.rubric_coverage < WEAK_THRESHOLD][:2]
    weakest_keys = [c.key for c in reversed(competencies) if c.rubric_coverage < WEAK_THRESHOLD][:2]
    required = session.job_snapshot.get("required_skills", [])
    requirements = JobRequirements(
        addressed=[s for s in required if s in mentioned_skills],
        not_discussed=[s for s in required if s not in mentioned_skills],
    )
    recurring_gaps = [text for text, _ in missed.most_common(5)]
    ml_method = None
    if ml_methods:
        ml_method = "heuristic_fallback" if "heuristic_fallback" in ml_methods else "ml_prediction"
    coverage_mean = round(sum(main_coverages) / len(main_coverages), 4) if main_coverages else None

    # ---- layer 5 aggregates ----
    dimensions = sorted(
        (
            DimensionScoreSummary(
                key=key,
                score=_to_100(sum(s for s, _, _ in values) / len(values)),
                answers=len(values),
                evidence=[
                    DimensionEvidence(question_number=n, quote=quote[:300])
                    for _, n, quote in values[:3]
                ],
            )
            for key, values in dimension_scores.items()
        ),
        key=lambda d: -d.score,
    )
    overall = (
        int(round(sum(d.score for d in dimensions) / len(dimensions) / 5) * 5)
        if dimensions
        else None
    )
    provider = get_llm_provider()
    ai_scores = AiScores(
        available=bool(dimensions),
        provider=", ".join(sorted(ai_providers)) or None,
        overall=overall,
        dimensions=dimensions,
        reason_unavailable=None
        if dimensions
        else ("no_model" if not getattr(provider, "generative", False) else "no_scores"),
    )

    # ---- skill gaps, resources and practice ----
    taxonomy = get_catalog()
    # Most specific first: gaps seen in the answers, then weak competencies, then job
    # requirements that never came up (capped, so they can't crowd out the others).
    gaps: list[SkillGap] = []
    for gap, _ in ai_gaps.most_common(3):
        canonical = taxonomy.canonical(gap) or gap.split("(")[0].strip()[:60]
        if canonical not in {g.skill for g in gaps}:
            gaps.append(SkillGap(skill=canonical, source="ai_assessment"))
    for key in weakest_keys:
        gaps.append(SkillGap(skill=COMPETENCIES.get(key, key), source="weak_competency"))
    for s in requirements.not_discussed[:4]:
        if s not in {g.skill for g in gaps}:
            gaps.append(SkillGap(skill=s, source="job_requirement_not_discussed"))
    learning = get_learning_catalog()
    resources: list[dict[str, Any]] = []
    exercises: list[str] = []
    for gap in gaps:
        entry = learning.skill(gap.skill)
        if entry:
            resources += [
                {**r.model_dump(mode="json"), "skill": gap.skill} for r in entry.resources[:2]
            ]
            exercises += entry.exercises[:1]
    for key in weakest_keys:
        comp = learning.competencies.get(key)
        if comp:
            resources += [
                {**r.model_dump(mode="json"), "skill": comp.title} for r in comp.resources[:1]
            ]
            exercises += comp.exercises[:1]

    summary_input = SessionSummaryInput(
        job_title=session.job_title,
        interview_type=session.interview_type,
        questions_answered=main_answered,
        strongest_competencies=strongest,
        weakest_competencies=weakest,
        missed_points=recurring_gaps,
        required_skills_not_discussed=requirements.not_discussed,
        technical_estimates=dict(estimates),
        language=session.language,
    )
    summary: dict[str, Any] | None
    try:
        summary = call_provider(
            lambda: provider.write_session_summary(summary_input), SessionSummary
        ).model_dump()
    except ProviderError:
        summary = None
    llm_providers.add(provider.name)

    voice = _voice_summary(session)
    limitations = list(BASE_LIMITATIONS)
    limitations.insert(
        3, AI_LIMITATION if getattr(provider, "generative", False) else MOCK_LIMITATION
    )
    if voice:
        limitations.insert(4, VOICE_LIMITATION)

    return ReportContent(
        job_title=session.job_title,
        interview_type=session.interview_type,
        mode=session.mode,
        language=session.language,
        ended_reason=(session.engine_state or {}).get("ended_reason"),
        overview=Overview(
            main_questions_answered=main_answered,
            follow_ups_answered=sum(
                1 for q in session.questions if q.kind == "follow_up" and q.answer
            ),
            rubric_coverage=coverage_mean,
            technical_estimates=dict(estimates),
            ml_method=ml_method,  # type: ignore[arg-type]
        ),
        competencies=competencies,
        strongest=strongest,
        weakest=weakest,
        recurring_gaps=recurring_gaps,
        job_requirements=requirements,
        summary=summary,
        summary_source=provider.name,
        questions=question_reports,
        methodology=Methodology(
            methodology_version=METHODOLOGY_VERSION,
            bank_version=session.bank_version,
            model_versions=sorted(model_versions),
            llm_provider=", ".join(sorted(llm_providers)),
            limitations=limitations,
        ),
        ai_scores=ai_scores,
        voice=voice,
        skill_gaps=gaps[:8],
        resources=resources[:8],
        practice_exercises=list(dict.fromkeys(exercises))[:6],
        readiness=_readiness(overall, coverage_mean),
        incorrect_answers=sorted(incorrect),
        incomplete_answers=sorted(set(incomplete) - set(incorrect)),
    )


def _comparison(
    db: Session, session: InterviewSession, content: ReportContent
) -> Comparison | None:
    """Compare with the most recent earlier report of the same interview type (like with like)."""
    previous = db.execute(
        select(SessionReport, InterviewSession)
        .join(InterviewSession, InterviewSession.id == SessionReport.session_id)
        .where(
            InterviewSession.user_id == session.user_id,
            InterviewSession.id != session.id,
            InterviewSession.interview_type == session.interview_type,
            InterviewSession.created_at < session.created_at,
        )
        .order_by(InterviewSession.created_at.desc())
        .limit(5)
    ).all()
    for report, prev_session in previous:
        prev = ReportContent.model_validate(report.content)
        if (
            content.ai_scores
            and content.ai_scores.overall is not None
            and prev.ai_scores
            and prev.ai_scores.overall is not None
        ):
            metric, before, now = (
                "ai_overall",
                float(prev.ai_scores.overall),
                float(content.ai_scores.overall),
            )
        elif (
            content.overview.rubric_coverage is not None
            and prev.overview.rubric_coverage is not None
        ):
            metric, before, now = (
                "rubric_coverage",
                prev.overview.rubric_coverage,
                content.overview.rubric_coverage,
            )
        else:
            continue
        return Comparison(
            previous_interview_id=prev_session.id,
            previous_date=prev_session.created_at,
            metric=metric,  # type: ignore[arg-type]
            previous=before,
            current=now,
            delta=round(now - before, 4),
        )
    return None


def ensure_report(db: Session, session: InterviewSession) -> SessionReport:
    """Return the saved report for a completed session, building and saving it once."""
    stored = db.scalar(select(SessionReport).where(SessionReport.session_id == session.id))
    if stored is not None:
        return stored
    evaluations = ensure_session_evaluated(db, session)
    answered = sum(1 for q in session.questions if q.answer is not None)
    if len(evaluations) < answered:
        # Some answers couldn't be evaluated (a failure). Don't freeze an incomplete report:
        # retry on the next request, and only build it as-is after a few attempts.
        attempts = int((session.engine_state or {}).get("report_attempts", 0)) + 1
        session.engine_state = {**(session.engine_state or {}), "report_attempts": attempts}
        db.commit()
        if attempts < MAX_REPORT_ATTEMPTS:
            raise ReportNotReady(f"{answered - len(evaluations)} answer(s) not evaluated yet")
    content = build_report(session, evaluations)
    content.comparison = _comparison(db, session, content)
    stored = SessionReport(
        session_id=session.id,
        methodology_version=METHODOLOGY_VERSION,
        content=content.model_dump(mode="json"),
    )
    db.add(stored)
    try:
        db.commit()
        logger.info("report created", extra={"fields": {"interview_id": str(session.id)}})
    except IntegrityError:
        # Two jobs built the report at the same moment: keep the one already saved.
        db.rollback()
        stored = db.scalar(select(SessionReport).where(SessionReport.session_id == session.id))
        if stored is None:
            raise
    db.refresh(stored)
    return stored


def get_report_or_status(
    db: Session, user: User, session_id: uuid.UUID
) -> ReportOut | dict[str, Any]:
    """The frozen report, or {"status": "processing", ...} while it is being built."""
    session = load_session(db, user, session_id)
    if session.status != "completed":
        raise AppError(
            409, "report_not_available", "A report is available once the interview is completed."
        )
    stored = db.scalar(select(SessionReport).where(SessionReport.session_id == session.id))
    if stored is None:
        if not report_job_running(session.id):
            schedule_report(session.id)  # (re)start the job, e.g. after a server restart
        stored = db.scalar(select(SessionReport).where(SessionReport.session_id == session.id))
    if stored is None:
        done, total = evaluation_progress(db, session)
        return {"status": "processing", "evaluated": done, "total": total}
    return ReportOut(
        interview_id=session.id,
        created_at=stored.created_at,
        methodology_version=stored.methodology_version,
        content=ReportContent.model_validate(stored.content),
    )
