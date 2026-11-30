"""Pick interview questions for one session: deterministic and explainable.

Every candidate question gets a score built from simple, visible rules. The highest
scores win, and each chosen question records *why* it was chosen ("selection_reason"),
which the UI shows.

    +3    question is written for the job's (closest) role
    +1    question applies to any role
    +2    per job *required* skill the question covers
    +1    per job *preferred* or *mentioned* skill the question covers
    +0.5  per skill the question shares with your CV
    -10   you were asked this question in one of your last 3 sessions (so it only comes
          back when nothing else fits)
    -1    another already-chosen question focuses on the same skill (keeps variety)

Ties are broken by a hash of (session id, question id): stable for one session, but
different between sessions, so repeated practice doesn't always give the same order.
"""

import hashlib
import math
from dataclasses import dataclass, field

from app.questions.bank import BankQuestion, get_bank
from app.questions.templates import TemplateQuestion, project_deep_dive, skill_experience, skill_gap

TECHNICAL_TYPES = {"technical", "problem_solving"}
BEHAVIOURAL_TYPES = {"behavioral", "situational"}
HR_TYPES = {"hr"}


@dataclass
class SelectionContext:
    session_seed: str
    interview_type: str  # technical | behavioral | hr | mixed
    num_questions: int
    role_key: str | None
    seniority: str | None
    required_skills: list[str]
    preferred_skills: list[str]
    mentioned_skills: list[str]
    cv_skills: list[str] = field(default_factory=list)
    cv_projects: list[str] = field(default_factory=list)
    recent_question_ids: set[str] = field(default_factory=set)


@dataclass
class Selected:
    """A chosen question: either from the bank or from a personalised template."""

    bank: BankQuestion | None
    template: TemplateQuestion | None
    reason: str


def _tiebreak(seed: str, question_id: str) -> float:
    digest = hashlib.sha256(f"{seed}:{question_id}".encode()).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def _score(q: BankQuestion, ctx: SelectionContext) -> tuple[float, list[str]]:
    score, reasons = 0.0, []
    if ctx.role_key and ctx.role_key in q.roles:
        score += 3
        reasons.append("written for this role")
    elif "any" in q.roles:
        score += 1
        reasons.append("relevant to any role")
    required = [s for s in q.skills if s in ctx.required_skills]
    other = [s for s in q.skills if s in ctx.preferred_skills or s in ctx.mentioned_skills]
    cv = [s for s in q.skills if s in ctx.cv_skills]
    score += 2 * len(required) + len(other) + 0.5 * len(cv)
    if required:
        reasons.append(
            "covers required skill" + ("s " if len(required) > 1 else " ") + ", ".join(required)
        )
    if other:
        reasons.append("covers " + ", ".join(other) + " from the job description")
    if cv:
        reasons.append(
            ", ".join(cv) + " also appear" + ("" if len(cv) > 1 else "s") + " in your CV"
        )
    if q.id in ctx.recent_question_ids:
        score -= 10
        reasons.append("asked recently, so ranked lower")
    return score, reasons


def _eligible(q: BankQuestion, ctx: SelectionContext, types: set[str]) -> bool:
    if q.type not in types:
        return False
    if not ({"any", ctx.role_key} & set(q.roles)):
        return False
    return ctx.seniority is None or ctx.seniority in q.seniority


def _pick_from_bank(ctx: SelectionContext, types: set[str], count: int) -> list[Selected]:
    if count <= 0:
        return []
    pool = [q for q in get_bank().questions.values() if _eligible(q, ctx, types)]
    if len(pool) < count:  # small pool: relax the seniority filter rather than return too few
        relaxed = SelectionContext(**{**ctx.__dict__, "seniority": None})
        pool = [q for q in get_bank().questions.values() if _eligible(q, relaxed, types)]
    if len(pool) < count:  # still too few (e.g. technical questions for a general role)
        pool = [q for q in get_bank().questions.values() if q.type in types]

    chosen: list[Selected] = []
    used_skills: set[str] = set()
    remaining = list(pool)
    while remaining and len(chosen) < count:

        def rank(q: BankQuestion) -> tuple[float, float]:
            score, _ = _score(q, ctx)
            if q.skills and q.skills[0] in used_skills:
                score -= 1
            return (score, _tiebreak(ctx.session_seed, q.id))

        best = max(remaining, key=rank)
        remaining.remove(best)
        _, reasons = _score(best, ctx)
        if best.skills:
            used_skills.add(best.skills[0])
        reason = (
            "Chosen because it is " + "; ".join(reasons) + "." if reasons else "General question."
        )
        chosen.append(Selected(bank=best, template=None, reason=reason))
    return chosen


def _personalised(ctx: SelectionContext, limit: int) -> list[Selected]:
    """Up to `limit` CV-based questions: shared skill first, then a project, then a gap."""
    if limit <= 0:
        return []
    options: list[TemplateQuestion] = []
    shared = [s for s in ctx.required_skills + ctx.preferred_skills if s in ctx.cv_skills]
    if shared:
        options.append(skill_experience(shared[0]))
    if ctx.cv_projects:
        options.append(project_deep_dive(ctx.cv_projects[0]))
    if ctx.cv_skills:  # only point out a gap if we actually have CV data to compare
        gaps = [s for s in ctx.required_skills if s not in ctx.cv_skills]
        if gaps:
            options.append(skill_gap(gaps[0]))
    return [Selected(bank=None, template=t, reason=t.reason) for t in options[:limit]]


def select_questions(ctx: SelectionContext) -> list[Selected]:
    n = ctx.num_questions
    if ctx.interview_type == "technical":
        return _pick_from_bank(ctx, TECHNICAL_TYPES, n)
    if ctx.interview_type == "hr":
        # Screening interview: HR questions, plus one behavioural question for depth.
        behavioural = _pick_from_bank(ctx, BEHAVIOURAL_TYPES, 1 if n >= 4 else 0)
        return _pick_from_bank(ctx, HR_TYPES, n - len(behavioural)) + behavioural
    if ctx.interview_type == "behavioral":
        personal = _personalised(ctx, limit=min(2, n - 1))
        return personal + _pick_from_bank(ctx, BEHAVIOURAL_TYPES, n - len(personal))
    # mixed: about 60% technical, the rest behavioural, including one personalised question
    technical_count = math.ceil(n * 0.6)
    personal = _personalised(ctx, limit=1 if n - technical_count >= 2 else 0)
    behavioural = _pick_from_bank(ctx, BEHAVIOURAL_TYPES, n - technical_count - len(personal))
    technical = _pick_from_bank(ctx, TECHNICAL_TYPES, technical_count)
    # Start with a personal question as a warm-up, then technical, then behavioural.
    return personal + technical + behavioural
