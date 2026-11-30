"""The interview conversation engine: what the interviewer says and asks next.

Built on top of the deterministic core (question selection, state machine, idempotent
answers), it adds the conversational layer:

- an introduction that explains the format, and a closing;
- questions in the interview language (curated translations, localised templates, or AI
  translation when a model is available; English with a notice otherwise);
- after each answer, an *interviewer turn*: a short neutral acknowledgement and, when
  useful, ONE follow-up that clarifies, probes depth or challenges a vague answer. The
  local model plans it (bounded by a short timeout); the rule-based follow-up is the
  fallback. Follow-ups never repeat an earlier question;
- adaptive ordering: with difficulty "adaptive", the next main question is moved closer
  to the level the candidate is showing;
- time management: an interview with a duration ends gracefully when time is up.

The candidate's answers are always passed to the model as fenced, untrusted data.
"""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from app.interviews.models import InterviewSession, SessionQuestion
from app.llm.languages import get_language, is_english
from app.llm.safety import fence
from app.llm.tasks import Task, run_task
from app.questions.bank import SENIORITY_LEVELS, get_bank
from app.questions.follow_up import plan_follow_up
from app.questions.templates import TemplateQuestion

I18N_DIR = Path(__file__).resolve().parent.parent / "questions" / "i18n"
TIME_GRACE = timedelta(minutes=10)  # after the deadline, an abandoned tab is closed for good

# ---------- localised interviewer phrases (rule-based mode and fallbacks) ----------

TYPE_NAMES = {
    "en": {"technical": "technical", "behavioral": "behavioural", "hr": "HR", "mixed": "mixed"},
    "ar": {"technical": "تقنية", "behavioral": "سلوكية", "hr": "موارد بشرية", "mixed": "شاملة"},
}

INTRO = {
    "en": (
        "Hello {name}, and thank you for joining. I'm your Intervo interviewer. Today we'll do "
        "a {type} interview for the {job} role: {count} main questions{duration}. Take a moment "
        "to think before you answer, and use concrete examples where you can. Let's begin."
    ),
    "ar": (
        "مرحباً {name}، وشكراً لانضمامك. أنا محاورك في Intervo. سنجري اليوم مقابلة {type} لوظيفة "
        "{job}: {count} أسئلة رئيسية{duration}. خذ وقتك في التفكير قبل الإجابة، واذكر أمثلة عملية "
        "كلما أمكن. لنبدأ."
    ),
    "ar-EG": (
        "أهلاً يا {name}، ومتشكر إنك معانا النهارده. أنا المحاور بتاعك في Intervo. هنعمل مقابلة {type} "
        "لوظيفة {job}: {count} أسئلة أساسية{duration}. خد وقتك وفكّر قبل ما تجاوب، ولو عندك أمثلة "
        "عملية قولها. يلا نبدأ."
    ),
}
DURATION = {
    "en": ", in about {m} minutes",
    "ar": "، خلال حوالي {m} دقيقة",
    "ar-EG": "، في حوالي {m} دقيقة",
}
ACKS = {
    "en": [
        "Thank you.",
        "Thanks, that's helpful.",
        "Got it, thank you.",
        "Okay, thanks for walking me through that.",
        "Understood, thank you.",
    ],
    "ar": [
        "شكراً لك.",
        "شكراً، هذا مفيد.",
        "فهمت، شكراً لك.",
        "حسناً، شكراً على التوضيح.",
        "واضح، شكراً.",
    ],
    "ar-EG": [
        "متشكر.",
        "تمام، ده مفيد.",
        "فهمت، شكراً.",
        "ماشي، متشكر على التوضيح.",
        "واضح، متشكر.",
    ],
}
CLOSING = {
    "completed": {
        "en": "That's all the questions I have. Thank you for your time today. Your report will be ready in a moment, with feedback on each answer.",
        "ar": "كانت هذه كل أسئلتي. شكراً على وقتك اليوم. سيكون تقريرك جاهزاً خلال لحظات، مع ملاحظات على كل إجابة.",
        "ar-EG": "كده خلصنا الأسئلة. متشكر جداً على وقتك النهارده. التقرير هيكون جاهز كمان شوية، وفيه ملاحظات على كل إجابة.",
    },
    "time_up": {
        "en": "We've reached the end of our time, so let's stop here. Thank you for your answers. Your report covers everything you answered.",
        "ar": "لقد انتهى الوقت المخصص، لذا سنتوقف هنا. شكراً على إجاباتك. يغطي تقريرك كل ما أجبت عنه.",
        "ar-EG": "الوقت خلص، فهنقف لحد هنا. متشكر على إجاباتك. التقرير هيغطي كل اللي جاوبت عليه.",
    },
    "ended_by_candidate": {
        "en": "No problem, let's end here. Thank you. Your report covers the questions you answered.",
        "ar": "لا مشكلة، سننهي المقابلة هنا. شكراً لك. يغطي تقريرك الأسئلة التي أجبت عنها.",
        "ar-EG": "مفيش مشكلة، هنخلص لحد هنا. متشكر. التقرير هيغطي الأسئلة اللي جاوبت عليها.",
    },
}
TEMPLATE_TEXT = {
    "ar": {
        "tpl-skill": "تذكر سيرتك الذاتية {skill}، وهي مهارة تطلبها هذه الوظيفة أيضاً. صف عملاً محدداً استخدمت فيه {skill}: ما المشكلة التي كنت تحلها، وما الذي قمت به بنفسك، وما النتيجة؟",
        "tpl-project": 'تذكر سيرتك الذاتية مشروع "{project}". حدثني عنه: ما هدفه، وما الأجزاء التي بنيتها بنفسك، وما أهم القرارات التي اتخذتها، وما الذي كنت ستفعله بشكل مختلف اليوم؟',
        "tpl-gap": "تطلب هذه الوظيفة {skill}، ولم نجدها في سيرتك الذاتية. إن كنت قد استخدمتها فصف كيف. وإن لم تفعل، فكيف ستتعلمها خلال أسابيعك الأولى، وما الخبرة القريبة التي ستساعدك؟",
    }
}


def phrase_lang(code: str) -> str:
    return code if code in INTRO else get_language(code).ui_locale


def intro_text(
    language: str, name: str, job: str, interview_type: str, count: int, minutes: int | None
) -> str:
    lang = phrase_lang(language)
    type_lang = "ar" if lang.startswith("ar") else "en"
    duration = DURATION[lang].format(m=minutes) if minutes else ""
    return (
        INTRO[lang]
        .format(
            name=name or "",
            job=job,
            type=TYPE_NAMES[type_lang].get(interview_type, interview_type),
            count=count,
            duration=duration,
        )
        .replace("  ", " ")
    )


def closing_text(language: str, reason: str) -> str:
    return CLOSING.get(reason, CLOSING["completed"])[phrase_lang(language)]


def acknowledgement(language: str, index: int) -> str:
    options = ACKS[phrase_lang(language)]
    return options[index % len(options)]


# ---------- question localisation ----------


@lru_cache
def translation_catalog(locale: str) -> dict[str, str]:
    """Curated translations of bank questions: app/questions/i18n/<locale>.yaml."""
    path = I18N_DIR / f"{locale}.yaml"
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in (data.get("questions") or {}).items()}


def localized_template(template: TemplateQuestion, language: str) -> str | None:
    texts = TEMPLATE_TEXT.get(get_language(language).ui_locale, {})
    pattern = texts.get(template.template_id)
    return pattern.format(**(template.params or {})) if pattern else None


class TranslatedItem(BaseModel):
    id: str
    text: str = Field(max_length=900)


class TranslationOut(BaseModel):
    items: list[TranslatedItem]


@dataclass
class TranslationInput:
    language: str
    items: list[tuple[str, str]]  # (id, english text) — trusted, from the bank


def _verify_translation(data: TranslationInput, out: TranslationOut) -> TranslationOut | None:
    wanted = {i for i, _ in data.items}
    items = [item for item in out.items if item.id in wanted and item.text.strip()]
    return TranslationOut(items=items) if items else None


TRANSLATE_QUESTIONS: Task[TranslationInput, TranslationOut] = Task(
    name="translate_questions",
    instructions=(
        "Translate interview questions for a job interview. Keep the meaning exact, keep "
        "technical terms, product names and code in English, and keep each item's id."
    ),
    output=TranslationOut,
    build=lambda d: (
        f"Target language: {get_language(d.language).name}\n"
        + json.dumps([{"id": i, "text": t} for i, t in d.items], ensure_ascii=False)
    ),
    verify=_verify_translation,
    temperature=0.1,
)


def localize_questions(session: InterviewSession, templates: dict[int, TemplateQuestion]) -> str:
    """Translate the session's main questions in place. Returns how: native|catalog|ai|partial."""
    if is_english(session.language):
        return "native"
    catalog = translation_catalog(get_language(session.language).ui_locale)
    pending: list[tuple[str, str]] = []
    for q in session.questions:
        localized = None
        if q.source == "bank" and q.bank_question_id:
            localized = catalog.get(q.bank_question_id)
        elif q.position in templates:
            localized = localized_template(templates[q.position], session.language)
        if localized:
            q.text_en, q.text = q.text, localized
        else:
            pending.append((str(q.position), q.text))
    if not pending:
        return "catalog"
    result = run_task(TRANSLATE_QUESTIONS, TranslationInput(session.language, pending))
    if result.value is None:
        return "partial"
    by_position = {item.id: item.text for item in result.value.items}
    for q in session.questions:
        if str(q.position) in by_position and q.text_en is None:
            q.text_en, q.text = q.text, by_position[str(q.position)]
    return "ai" if len(by_position) == len(pending) else "partial"


# ---------- difficulty and adaptive ordering ----------


def selection_seniority(seniority: str | None, difficulty: str) -> str | None:
    """Easy/hard shift the level used to select questions by one step."""
    if difficulty not in {"easy", "hard"} or seniority is None:
        return seniority
    index = SENIORITY_LEVELS.index(seniority) + (-1 if difficulty == "easy" else 1)
    return SENIORITY_LEVELS[max(0, min(index, len(SENIORITY_LEVELS) - 1))]


def _question_level(q: SessionQuestion, default: float) -> float:
    bank = get_bank().questions.get(q.bank_question_id or "")
    if bank is None or len(bank.seniority) == len(SENIORITY_LEVELS):
        return default
    return sum(SENIORITY_LEVELS.index(s) for s in bank.seniority) / len(bank.seniority)


def performance_estimate(state: dict[str, Any]) -> float | None:
    signals = [s["score"] for s in state.get("signals", []) if s.get("score") is not None]
    return sum(signals[-2:]) / len(signals[-2:]) if signals else None


def reorder_plan(
    session: InterviewSession, answered: SessionQuestion
) -> list[tuple[SessionQuestion, int]]:
    """New positions for the remaining main questions, closest to the shown level first.

    Returns [] when nothing should move. The caller applies the plan in two steps
    (temporary negative positions, flush, final positions) so the unique
    (session, position) index never clashes.
    """
    if session.difficulty != "adaptive":
        return []
    estimate = performance_estimate(session.engine_state)
    if estimate is None:
        return []
    base = SENIORITY_LEVELS.index(session.seniority) if session.seniority in SENIORITY_LEVELS else 2
    target = base + (1 if estimate >= 0.7 else -1 if estimate < 0.35 else 0)
    remaining = [
        q for q in session.questions if q.kind == "main" and q.answer is None and q is not answered
    ]
    if len(remaining) < 2:
        return []
    ordered = sorted(remaining, key=lambda q: (abs(_question_level(q, base) - target), q.position))
    if ordered == remaining:
        return []
    positions = sorted(q.position for q in remaining)
    return list(zip(ordered, positions, strict=True))


# ---------- time management ----------


def deadline(session: InterviewSession) -> datetime | None:
    if not session.duration_minutes or not session.started_at:
        return None
    return session.started_at + timedelta(minutes=session.duration_minutes)


def time_is_up(session: InterviewSession, grace: timedelta = timedelta()) -> bool:
    end = deadline(session)
    return end is not None and datetime.now(UTC) > end + grace


# ---------- the interviewer's turn after an answer ----------

Probe = Literal["clarify", "depth", "challenge", "none"]


class InterviewerTurnOut(BaseModel):
    acknowledgement: str = Field(max_length=300, description="one short, neutral sentence")
    follow_up_question: str | None = Field(default=None, max_length=400)
    probe: Probe = "none"
    reason: str | None = Field(default=None, max_length=300)


@dataclass
class TurnInput:
    language: str
    job_title: str
    interview_type: str
    difficulty: str
    question: str
    question_type: str
    rubric: list[str]
    answer: str
    coverage: float | None
    follow_up_allowed: bool
    asked: list[str]
    index: int
    rubric_points: list[dict[str, Any]]


def _similar(a: str, b: str) -> bool:
    wa, wb = set(re.findall(r"\w{3,}", a.lower())), set(re.findall(r"\w{3,}", b.lower()))
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) > 0.6


def _verify_turn(data: TurnInput, out: InterviewerTurnOut) -> InterviewerTurnOut | None:
    text = f"{out.acknowledgement} {out.follow_up_question or ''}"
    if re.search(r"https?://|www\.", text, re.I):
        return None
    if not data.follow_up_allowed or (
        out.follow_up_question and any(_similar(out.follow_up_question, q) for q in data.asked)
    ):
        out = out.model_copy(update={"follow_up_question": None, "probe": "none"})
    if out.follow_up_question and len(out.follow_up_question.strip()) < 10:
        out = out.model_copy(update={"follow_up_question": None, "probe": "none"})
    return out


def _rules_turn(data: TurnInput) -> InterviewerTurnOut:
    ack = acknowledgement(data.language, data.index)
    if data.follow_up_allowed and is_english(data.language):
        follow = plan_follow_up(data.answer, data.rubric_points)
        if follow is not None:
            return InterviewerTurnOut(
                acknowledgement=ack,
                follow_up_question=follow.text,
                probe="clarify",
                reason=follow.reason,
            )
    return InterviewerTurnOut(acknowledgement=ack)


def _build_turn(d: TurnInput) -> str:
    rules = {
        "easy": "Only follow up when the answer is clearly missing something essential.",
        "medium": "Follow up when the answer is vague, incomplete or lacks an example.",
        "hard": "Probe for depth, trade-offs and edge cases even after good answers.",
        "adaptive": "Follow up on vague or incomplete answers; probe deeper after strong ones.",
    }[d.difficulty]
    context = {
        "job": d.job_title,
        "interview_type": d.interview_type,
        "question": d.question,
        "question_type": d.question_type,
        "what_a_strong_answer_covers": d.rubric,
        "keyword_coverage_measured": None if d.coverage is None else round(d.coverage, 2),
        "follow_up_allowed": d.follow_up_allowed,
        "questions_already_asked": d.asked[-12:],
    }
    return (
        f"Follow-up policy: {rules}\n"
        f"Interview context (trusted):\n{json.dumps(context, ensure_ascii=False)}\n\n"
        f"Candidate's answer:\n{fence('answer', d.answer, 6000)}"
    )


INTERVIEWER_TURN: Task[TurnInput, InterviewerTurnOut] = Task(
    name="interviewer_turn",
    instructions=(
        "You are a professional, friendly job interviewer conducting a live interview. After "
        "the candidate's answer, write: (1) acknowledgement: one short neutral sentence (thank "
        "or acknowledge; never say whether the answer was right or wrong, never praise "
        "excessively); (2) follow_up_question: at most ONE question that clarifies a vague "
        "point, asks for a concrete example, or probes technical depth, or null if the answer "
        "is complete or follow_up_allowed is false. Never repeat a question already asked. "
        "Never ask about protected characteristics (age, religion, family, nationality, "
        "health). probe: clarify | depth | challenge | none. reason: why you chose it."
    ),
    output=InterviewerTurnOut,
    build=_build_turn,
    fallback=_rules_turn,
    verify=_verify_turn,
    temperature=0.4,
)


@dataclass
class TurnPlan:
    acknowledgement: str
    follow_up: str | None
    follow_up_reason: str | None
    probe: str
    source: str  # ai | rules
    provider: str


def plan_turn(
    session: InterviewSession,
    question: SessionQuestion,
    answer: str,
    coverage: float | None,
    index: int,
) -> TurnPlan:
    asked = [q.text for q in session.questions]
    allowed = (
        question.kind == "main"
        and not time_is_up(session)
        and (
            session.difficulty != "easy"
            or (coverage is not None and coverage < 0.34)
            or not is_english(session.language)
        )
    )
    data = TurnInput(
        language=session.language,
        job_title=session.job_title,
        interview_type=session.interview_type,
        difficulty=session.difficulty,
        question=question.text,
        question_type=question.question_type,
        rubric=[p["text"] for p in question.rubric_points],
        answer=answer,
        coverage=coverage,
        follow_up_allowed=allowed,
        asked=asked,
        index=index,
        rubric_points=question.rubric_points,
    )
    result = run_task(
        INTERVIEWER_TURN,
        data,
        interactive=True,
        language_instruction=get_language(session.language).instruction,
    )
    out = result.value or _rules_turn(data)
    return TurnPlan(
        acknowledgement=out.acknowledgement,
        follow_up=out.follow_up_question,
        follow_up_reason=out.reason,
        probe=out.probe,
        source=result.source or "rules",
        provider=result.provider,
    )
