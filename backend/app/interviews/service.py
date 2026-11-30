"""Interview session logic: create, start, answer (with the interviewer's turn), finish, read.

Question positions are spaced by 10 (10, 20, 30...), so a follow-up can be inserted right
after its parent (parent position + 5) without renumbering anything.

Answer flow (submit_answer):
1. Read the session WITHOUT a lock and validate the submission.
2. Plan the interviewer's turn (acknowledgement + optional follow-up). This may call the
   local model, so it happens outside any database lock, bounded by a short timeout.
3. Lock the session row, validate again (a concurrent retry may have won), store the
   answer, the follow-up or the next question's preface, adapt the order, handle time.
4. Commit, then evaluate in the background (the user never waits for evaluation).
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.models import User
from app.core.errors import AppError
from app.cv.schemas import CvProfileData
from app.cv.service import get_cv
from app.evaluation.jobs import schedule_answer_evaluation, schedule_report
from app.evaluation.rubric import rubric_coverage
from app.interviews import engine, state
from app.interviews.models import Answer, InterviewSession, SessionQuestion
from app.interviews.schemas import (
    AnswerCreate,
    AnswerOut,
    ConversationTurn,
    InterviewCreate,
    InterviewOut,
    InterviewSummary,
    Progress,
    QuestionOut,
    RubricPointOut,
)
from app.jobs.schemas import JobAnalysis
from app.jobs.service import get_job
from app.llm.languages import detect_script_language, is_english
from app.llm.tasks import ai_available
from app.profiles.models import CandidateProfile
from app.questions.bank import get_bank
from app.questions.follow_up import plan_follow_up
from app.questions.selection import SelectionContext, select_questions
from app.questions.templates import TemplateQuestion

logger = logging.getLogger(__name__)

POSITION_STEP = 10
RECENT_SESSIONS_FOR_REPEATS = 3


# ---------- reading ----------


def load_session(
    db: Session, user: User, session_id: uuid.UUID, lock: bool = False
) -> InterviewSession:
    query = (
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == user.id)
        .options(selectinload(InterviewSession.questions).selectinload(SessionQuestion.answer))
    )
    if lock:
        # Row lock: two simultaneous answer submissions for the same session are handled
        # one after the other, so they can't both pass the checks below. populate_existing
        # refreshes objects already loaded earlier in this request.
        query = query.with_for_update(of=InterviewSession).execution_options(populate_existing=True)
    session = db.scalar(query)
    if session is None:
        raise AppError(404, "interview_not_found", "Interview not found.")
    if state.expire_if_inactive(session):
        db.commit()
    elif session.status == "in_progress" and engine.time_is_up(session, engine.TIME_GRACE):
        # The time ran out long ago (e.g. the tab was closed): close it gracefully.
        end_interview(session, "time_up")
        db.commit()
        if session.status == "completed":
            schedule_report(session.id)
    return session


def _current(session: InterviewSession) -> SessionQuestion | None:
    if session.status != "in_progress":
        return None
    return next((q for q in session.questions if q.answer is None), None)


def _progress(session: InterviewSession) -> Progress:
    main = [q for q in session.questions if q.kind == "main"]
    return Progress(
        main_answered=sum(1 for q in main if q.answer is not None),
        main_total=len(main) or session.num_questions,
        follow_ups=sum(1 for q in session.questions if q.kind == "follow_up"),
    )


def _question_out(q: SessionQuestion, number: int, reveal: bool) -> QuestionOut:
    return QuestionOut(
        id=q.id,
        number=number,
        kind=q.kind,  # type: ignore[arg-type]
        parent_id=q.parent_id,
        source=q.source,  # type: ignore[arg-type]
        question_type=q.question_type,
        text=q.text,
        competencies=q.competencies,
        skills=q.skills,
        selection_reason=q.selection_reason,
        preface=q.preface,
        text_en=q.text_en,
        answer=AnswerOut(
            id=q.answer.id,
            text=q.answer.text,
            submitted_at=q.answer.submitted_at,
            evaluation_status=q.answer.evaluation_status,  # type: ignore[arg-type]
            input_mode=q.answer.input_mode,  # type: ignore[arg-type]
        )
        if q.answer
        else None,
        reference_answer=q.reference_answer if reveal else None,
        rubric_points=[RubricPointOut(id=p["id"], text=p["text"]) for p in q.rubric_points]
        if reveal
        else None,
    )


def to_out(session: InterviewSession) -> InterviewOut:
    reveal = session.status == "completed"
    current = _current(session)
    visible: list[QuestionOut] = []
    current_out = None
    for number, q in enumerate(session.questions, start=1):
        if reveal or q.answer is not None or q is current:
            out = _question_out(q, number, reveal)
            visible.append(out)
            if q is current:
                current_out = out
    st = session.engine_state or {}
    return InterviewOut(
        id=session.id,
        status=session.status,  # type: ignore[arg-type]
        interview_type=session.interview_type,  # type: ignore[arg-type]
        mode=session.mode,  # type: ignore[arg-type]
        language=session.language,  # type: ignore[arg-type]
        difficulty=session.difficulty,  # type: ignore[arg-type]
        duration_minutes=session.duration_minutes,
        deadline=engine.deadline(session),
        num_questions=session.num_questions,
        seniority=session.seniority,  # type: ignore[arg-type]
        job_title=session.job_title,
        job_id=session.job_target_id,
        used_cv=session.cv_snapshot is not None,
        bank_version=session.bank_version,
        created_at=session.created_at,
        started_at=session.started_at,
        ended_at=session.ended_at,
        progress=_progress(session),
        conversation=[ConversationTurn.model_validate(t) for t in session.conversation or []],
        ended_reason=st.get("ended_reason"),
        translation=st.get("translation"),
        interviewer=st.get("interviewer", "rules"),
        current_question=current_out,
        questions=visible,
    )


def get_interview(db: Session, user: User, session_id: uuid.UUID) -> InterviewOut:
    return to_out(load_session(db, user, session_id))


def list_interviews(db: Session, user: User) -> list[InterviewSummary]:
    sessions = db.scalars(
        select(InterviewSession)
        .where(InterviewSession.user_id == user.id)
        .options(selectinload(InterviewSession.questions).selectinload(SessionQuestion.answer))
        .order_by(InterviewSession.created_at.desc())
        .limit(100)
    ).all()
    changed = [s for s in sessions if state.expire_if_inactive(s)]
    if changed:
        db.commit()
    return [
        InterviewSummary(
            id=s.id,
            status=s.status,  # type: ignore[arg-type]
            interview_type=s.interview_type,  # type: ignore[arg-type]
            mode=s.mode,  # type: ignore[arg-type]
            language=s.language,  # type: ignore[arg-type]
            job_title=s.job_title,
            created_at=s.created_at,
            ended_at=s.ended_at,
            progress=_progress(s),
        )
        for s in sessions
    ]


# ---------- creating and starting ----------


def create_interview(db: Session, user: User, body: InterviewCreate) -> InterviewSession:
    job = get_job(db, user, body.job_id)  # 404 if it isn't this user's job
    analysis = JobAnalysis.model_validate(job.analysis)
    cv = get_cv(db, user) if body.use_cv else None
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    seniority = body.seniority or analysis.seniority or (profile.seniority if profile else None)
    language = body.language or (profile.preferred_language if profile else "en")

    session = InterviewSession(
        user_id=user.id,
        job_target_id=job.id,
        cv_document_id=cv.id if cv else None,
        status="draft",
        interview_type=body.interview_type,
        num_questions=body.question_count(),
        seniority=seniority,
        job_title=job.title,
        mode=body.mode,
        language=language,
        difficulty=body.difficulty,
        duration_minutes=body.duration_minutes,
        conversation=[],
        engine_state={},
        # Snapshots: later edits to the job or CV don't change this interview.
        job_snapshot={**analysis.model_dump(mode="json"), "role_key": job.role_key},
        cv_snapshot=CvProfileData.model_validate(cv.reviewed).model_dump(mode="json")
        if cv
        else None,
    )
    db.add(session)
    db.commit()
    return load_session(db, user, session.id)


def _recent_bank_ids(db: Session, user: User, exclude: uuid.UUID) -> set[str]:
    recent = db.scalars(
        select(InterviewSession.id)
        .where(
            InterviewSession.user_id == user.id,
            InterviewSession.id != exclude,
            InterviewSession.status != "draft",
        )
        .order_by(InterviewSession.created_at.desc())
        .limit(RECENT_SESSIONS_FOR_REPEATS)
    ).all()
    if not recent:
        return set()
    ids = db.scalars(
        select(SessionQuestion.bank_question_id).where(
            SessionQuestion.session_id.in_(recent), SessionQuestion.bank_question_id.is_not(None)
        )
    ).all()
    return {i for i in ids if i}


def start_interview(db: Session, user: User, session_id: uuid.UUID) -> InterviewOut:
    session = load_session(db, user, session_id, lock=True)
    state.transition(session, "in_progress")  # 409 unless it's a draft

    job = JobAnalysis.model_validate(session.job_snapshot)
    cv = CvProfileData.model_validate(session.cv_snapshot) if session.cv_snapshot else None
    ctx = SelectionContext(
        session_seed=str(session.id),
        interview_type=session.interview_type,
        num_questions=session.num_questions,
        role_key=session.job_snapshot.get("role_key") or job.closest_role_key,
        seniority=engine.selection_seniority(session.seniority, session.difficulty),
        required_skills=job.required_skills,
        preferred_skills=job.preferred_skills,
        mentioned_skills=job.mentioned_skills,
        cv_skills=cv.skills if cv else [],
        cv_projects=cv.projects if cv else [],
        recent_question_ids=_recent_bank_ids(db, user, session.id),
    )
    templates: dict[int, TemplateQuestion] = {}
    for index, chosen in enumerate(select_questions(ctx), start=1):
        position = index * POSITION_STEP
        if chosen.bank is not None:
            q = chosen.bank
            session.questions.append(
                SessionQuestion(
                    position=position,
                    kind="main",
                    source="bank",
                    bank_question_id=q.id,
                    question_type=q.type,
                    text=q.text,
                    competencies=q.competencies,
                    skills=q.skills,
                    rubric_points=[p.model_dump() for p in q.rubric_points],
                    reference_answer=q.reference_answer,
                    selection_reason=chosen.reason,
                )
            )
        elif chosen.template is not None:
            t = chosen.template
            templates[position] = t
            session.questions.append(
                SessionQuestion(
                    position=position,
                    kind="main",
                    source="template",
                    bank_question_id=None,
                    question_type=t.question_type,
                    text=t.text,
                    competencies=t.competencies,
                    skills=t.skills,
                    rubric_points=t.rubric_points,
                    reference_answer=None,
                    selection_reason=t.reason,
                )
            )
    session.bank_version = get_bank().version
    translation = engine.localize_questions(session, templates)

    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    first_name = profile.display_name.split()[0] if profile and profile.display_name else ""
    main_count = sum(1 for q in session.questions if q.kind == "main")
    session.conversation = [
        {
            "role": "interviewer",
            "kind": "intro",
            "text": engine.intro_text(
                session.language,
                first_name,
                session.job_title,
                session.interview_type,
                main_count,
                session.duration_minutes,
            ),
        }
    ]
    session.engine_state = {
        "translation": None if is_english(session.language) else translation,
        "interviewer": "ai" if ai_available() else "rules",
        "signals": [],
    }
    db.commit()
    logger.info(
        "interview started",
        extra={
            "fields": {
                "interview_id": str(session.id),
                "questions": len(session.questions),
                "mode": session.mode,
                "language": session.language,
            }
        },
    )
    return to_out(load_session(db, user, session.id))


# ---------- answering ----------


def _find_question(session: InterviewSession, question_id: uuid.UUID) -> SessionQuestion:
    question = next((q for q in session.questions if q.id == question_id), None)
    if question is None:
        raise AppError(404, "question_not_found", "That question isn't part of this interview.")
    return question


def _check_answerable(session: InterviewSession, question: SessionQuestion, key: str) -> bool:
    """Raise if the answer can't be accepted. True means "same submission already stored"."""
    if question.answer is not None:
        if question.answer.idempotency_key == key:
            return True  # the same submission arrived twice: no duplicate
        raise AppError(409, "already_answered", "This question has already been answered.")
    if session.status != "in_progress":
        raise AppError(
            409, "interview_not_active", f"This interview is {session.status.replace('_', ' ')}."
        )
    if question is not _current(session):
        raise AppError(409, "not_current_question", "Please answer the current question first.")
    return False


def end_interview(
    session: InterviewSession, reason: str, acknowledgement: str | None = None
) -> None:
    """Stop now: drop unanswered questions, then complete (or abandon if nothing was answered)."""
    for q in [q for q in session.questions if q.answer is None]:
        session.questions.remove(q)
    answered = any(q.answer is not None for q in session.questions)
    if session.status == "draft" or not answered:
        state.transition(session, "abandoned")
    else:
        state.transition(session, "completed")
        closing = engine.closing_text(session.language, reason)
        text = f"{acknowledgement} {closing}" if acknowledgement else closing
        session.conversation = [
            *(session.conversation or []),
            {"role": "interviewer", "kind": "closing", "text": text},
        ]
    session.engine_state = {**(session.engine_state or {}), "ended_reason": reason}


def _follow_up_rubric(
    question: SessionQuestion, answer: str, english: bool
) -> list[dict[str, Any]]:
    if not english:
        return question.rubric_points
    coverage = rubric_coverage(answer, question.rubric_points)
    missing = {p.id for p in coverage.missing}
    return [p for p in question.rubric_points if p["id"] in missing] or question.rubric_points


def submit_answer(
    db: Session, user: User, session_id: uuid.UUID, body: AnswerCreate, idempotency_key: str
) -> tuple[InterviewOut, bool]:
    """Save an answer. Returns (interview, created). created=False means a safe retry."""
    session = load_session(db, user, session_id)
    question = _find_question(session, body.question_id)
    if _check_answerable(session, question, idempotency_key):
        return to_out(session), False

    english = is_english(session.language)
    coverage = (
        rubric_coverage(body.text, question.rubric_points).ratio
        if english and question.rubric_points
        else None
    )
    index = sum(1 for q in session.questions if q.answer is not None)
    plan = engine.plan_turn(session, question, body.text, coverage, index)
    db.rollback()  # end the read-only transaction before taking the row lock

    session = load_session(db, user, session_id, lock=True)
    question = _find_question(session, body.question_id)
    if _check_answerable(session, question, idempotency_key):
        return to_out(session), False

    answer = Answer(
        text=body.text,
        idempotency_key=idempotency_key,
        input_mode=body.input_mode,
        language_detected=detect_script_language(body.text),
    )
    st = dict(session.engine_state or {})
    if body.input_mode == "voice":
        pending = dict(st.get("pending_audio") or {})
        answer.audio_metrics = pending.pop(str(question.id), None)
        st["pending_audio"] = pending
    question.answer = answer
    session.last_activity_at = datetime.now(UTC)
    st["signals"] = [
        *st.get("signals", []),
        {"q": str(question.id), "score": coverage if question.kind == "main" else None},
    ]
    if plan.source == "ai":
        st["interviewer"] = "ai"
    session.engine_state = st

    follow_up_added = False
    if plan.follow_up and question.kind == "main" and not engine.time_is_up(session):
        if plan.source == "rules":
            rule = plan_follow_up(body.text, question.rubric_points)
            rubric = [rule.rubric_point] if rule else question.rubric_points
            reason = rule.reason if rule else (plan.follow_up_reason or "Follow-up question.")
        else:
            rubric = _follow_up_rubric(question, body.text, english)
            reason = (
                f"Follow-up from the AI interviewer ({plan.probe}): {plan.follow_up_reason}"
                if plan.follow_up_reason
                else f"Follow-up from the AI interviewer ({plan.probe})."
            )
        session.questions.append(
            SessionQuestion(
                position=question.position + POSITION_STEP // 2,
                kind="follow_up",
                parent_id=question.id,
                source="ai_follow_up" if plan.source == "ai" else "follow_up",
                bank_question_id=None,
                question_type=question.question_type,
                text=plan.follow_up,
                competencies=question.competencies,
                skills=question.skills,
                rubric_points=rubric,  # type: ignore[arg-type]
                reference_answer=None,
                selection_reason=reason[:1000],
                preface=plan.acknowledgement,
            )
        )
        session.questions.sort(key=lambda q: q.position)
        follow_up_added = True

    reorder = [] if follow_up_added else engine.reorder_plan(session, question)
    if reorder:
        for q, pos in reorder:
            q.position = -pos  # temporary, so the unique (session, position) index never clashes
        db.flush()
        for q, pos in reorder:
            q.position = pos
        session.questions.sort(key=lambda q: q.position)
        session.engine_state = {
            **session.engine_state,
            "level_adjustments": session.engine_state.get("level_adjustments", 0) + 1,
        }

    if engine.time_is_up(session):
        end_interview(session, "time_up", plan.acknowledgement)
    elif _current(session) is None:
        end_interview(session, "completed", plan.acknowledgement)
    elif not follow_up_added:
        upcoming = _current(session)
        if upcoming is not None and upcoming.preface is None:
            upcoming.preface = plan.acknowledgement
    db.commit()
    # Evaluate after the answer is safely stored, in the background: if evaluation fails,
    # the answer is kept and evaluated again when the report is built.
    schedule_answer_evaluation(answer.id)
    if session.status == "completed":
        schedule_report(session.id)
    db.expire_all()  # background jobs update rows in their own sessions; re-read them
    return to_out(load_session(db, user, session.id)), True


def store_transcription(
    db: Session,
    user: User,
    session_id: uuid.UUID,
    question_id: uuid.UUID,
    audio_metrics: dict[str, Any],
) -> None:
    """Keep the audio observations of the current question until its answer is submitted."""
    session = load_session(db, user, session_id, lock=True)
    question = _find_question(session, question_id)
    if session.status != "in_progress" or question is not _current(session):
        raise AppError(409, "not_current_question", "This question isn't the current one.")
    st = dict(session.engine_state or {})
    st["pending_audio"] = {**(st.get("pending_audio") or {}), str(question.id): audio_metrics}
    session.engine_state = st
    db.commit()


def finish_interview(db: Session, user: User, session_id: uuid.UUID) -> InterviewOut:
    """End early on the candidate's request: answered questions still get a report."""
    session = load_session(db, user, session_id, lock=True)
    if session.status not in {"draft", "in_progress"}:
        raise AppError(
            409, "interview_not_active", f"This interview is {session.status.replace('_', ' ')}."
        )
    end_interview(session, "ended_by_candidate")
    db.commit()
    if session.status == "completed":
        schedule_report(session.id)
    db.expire_all()
    return to_out(load_session(db, user, session.id))


def abandon_interview(db: Session, user: User, session_id: uuid.UUID) -> InterviewOut:
    session = load_session(db, user, session_id, lock=True)
    state.transition(session, "abandoned")
    db.commit()
    return to_out(session)
