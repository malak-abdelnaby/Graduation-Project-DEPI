"""Personalised career roadmaps: readiness, skill gaps, milestones, adaptive refresh.

The backbone is deterministic and explainable:
- readiness = weighted mean of measured components (skill coverage of the target role,
  latest interview performance, profile completeness, experience fit);
- gaps = the target role's skills missing from the profile, weak interview competencies,
  skills flagged in recent reports;
- milestones come from the curated learning catalogue (resources, exercises, projects),
  ordered learn → practise → build → interview → reassess, with dependencies.

When a local model is available it only *rewrites* the goal, summary and milestone
wording in the user's language; it never adds links, skills or milestones.
"""

import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.models import User
from app.careers.service import get_career_profile, load_career_context
from app.core.errors import AppError
from app.evaluation.models import SessionReport
from app.interviews.models import InterviewSession
from app.jobs.analysis import analyse_description, get_roles
from app.jobs.models import JobTarget
from app.learning.catalog import get_learning_catalog
from app.llm.languages import get_language
from app.llm.safety import fence
from app.llm.tasks import Task, run_task
from app.questions.competencies import COMPETENCIES
from app.roadmaps.models import CareerRoadmap, RoadmapMilestone

YEARS_FOR_LEVEL = {"intern": 0, "junior": 1, "mid": 3, "senior": 5, "lead": 8}

TITLES = {
    "en": {
        "learn": "Learn {skill}",
        "practice": "Practise: {competency}",
        "project": "Build a project: {skills}",
        "interview": "Practise a {role} interview",
        "reassess": "Reassess your readiness",
        "learn_desc": "Get to the point where you can explain and use {skill} confidently in an interview.",
        "practice_desc": "Your recent interviews showed room to improve in {competency}.",
        "project_desc": "Apply what you learned in a portfolio project you can talk about in interviews.",
        "interview_desc": "Run a mock interview for {role} and compare your scores with the last one.",
        "reassess_desc": "Refresh this roadmap to update your readiness and gaps with your progress.",
        "goal": "Become ready for {role} roles",
    },
    "ar": {
        "learn": "تعلّم {skill}",
        "practice": "تدرّب على: {competency}",
        "project": "ابنِ مشروعاً: {skills}",
        "interview": "تدرّب على مقابلة {role}",
        "reassess": "أعد تقييم جاهزيتك",
        "learn_desc": "صل إلى مستوى تستطيع فيه شرح {skill} واستخدامها بثقة في المقابلة.",
        "practice_desc": "أظهرت مقابلاتك الأخيرة مجالاً للتحسن في {competency}.",
        "project_desc": "طبّق ما تعلمته في مشروع لمعرض أعمالك يمكنك الحديث عنه في المقابلات.",
        "interview_desc": "أجرِ مقابلة تجريبية لوظيفة {role} وقارن نتائجك بالمقابلة السابقة.",
        "reassess_desc": "حدّث خارطة الطريق لتحديث جاهزيتك وفجواتك وفق تقدمك.",
        "goal": "الوصول إلى الجاهزية لوظائف {role}",
    },
}


@dataclass
class TargetRole:
    title: str
    role_key: str | None
    required: list[str]
    preferred: list[str]
    seniority: str | None


def resolve_target(db: Session, user: User, title: str | None, role_key: str | None) -> TargetRole:
    roles = get_roles()
    ctx = load_career_context(db, user)
    key = role_key or ctx.target_role_key
    if key and key in roles:
        role = roles[key]
        return TargetRole(
            role.title, key, list(role.required_skills), list(role.preferred_skills), ctx.seniority
        )
    wanted = (title or (ctx.target_roles[0] if ctx.target_roles else "")).strip()
    job = db.scalar(
        select(JobTarget)
        .where(JobTarget.user_id == user.id)
        .order_by(JobTarget.created_at.desc())
        .limit(1)
    )
    if not wanted and job is not None:
        a = job.analysis
        return TargetRole(
            job.title,
            job.role_key,
            a.get("required_skills", []),
            a.get("preferred_skills", []),
            a.get("seniority") or ctx.seniority,
        )
    if not wanted:
        raise AppError(
            422, "target_role_required", "Set a target role in your career profile first."
        )
    analysis = analyse_description(wanted, wanted)
    if analysis.closest_role_key and analysis.closest_role_key in roles:
        role = roles[analysis.closest_role_key]
        return TargetRole(
            wanted, role.key, list(role.required_skills), list(role.preferred_skills), ctx.seniority
        )
    return TargetRole(
        wanted, None, analysis.required_skills, analysis.preferred_skills, ctx.seniority
    )


def _recent_reports(db: Session, user: User, limit: int = 5) -> list[dict[str, Any]]:
    return list(
        db.scalars(
            select(SessionReport.content)
            .join(InterviewSession, InterviewSession.id == SessionReport.session_id)
            .where(InterviewSession.user_id == user.id)
            .order_by(SessionReport.created_at.desc())
            .limit(limit)
        )
    )


def compute_readiness(
    db: Session, user: User, target: TargetRole
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Readiness (0-100, rules) and the gaps behind it."""
    ctx = load_career_context(db, user)
    profile = get_career_profile(db, user)
    have = set(ctx.skills)
    reports = _recent_reports(db, user)

    req_have = [s for s in target.required if s in have]
    pref_have = [s for s in target.preferred if s in have]
    components: dict[str, float | None] = {
        "required_skills": len(req_have) / len(target.required) if target.required else None,
        "preferred_skills": len(pref_have) / len(target.preferred) if target.preferred else None,
        "profile": profile.completeness / 100,
        "experience": None,
        "interviews": None,
    }
    if target.seniority and ctx.years_experience is not None:
        needed = YEARS_FOR_LEVEL.get(target.seniority, 2)
        components["experience"] = (
            1.0
            if ctx.years_experience >= needed
            else max(0.0, ctx.years_experience / max(needed, 1))
        )
    latest = reports[0] if reports else None
    if latest:
        ai = (latest.get("ai_scores") or {}).get("overall")
        coverage = (latest.get("overview") or {}).get("rubric_coverage")
        components["interviews"] = ai / 100 if ai is not None else coverage
    weights = {
        "required_skills": 0.4,
        "preferred_skills": 0.1,
        "profile": 0.1,
        "experience": 0.1,
        "interviews": 0.3,
    }
    known = {k: v for k, v in components.items() if v is not None}
    used = {k: w for k, w in weights.items() if k in known}
    score = (
        round(100 * sum(known[k] * w for k, w in used.items()) / sum(used.values())) if used else 0
    )
    level = (
        "ready"
        if score >= 75
        else "nearly_ready"
        if score >= 60
        else "developing"
        if score >= 40
        else "early"
    )

    gaps: list[dict[str, Any]] = []
    for s in target.required:
        if s not in have:
            gaps.append({"skill": s, "importance": "required", "source": "target_role"})
    for s in target.preferred:
        if s not in have:
            gaps.append({"skill": s, "importance": "preferred", "source": "target_role"})
    seen = {g["skill"] for g in gaps}
    for report in reports[:3]:
        for comp in report.get("competencies", []):
            if comp.get("rubric_coverage", 1) < 0.5 and comp["key"] not in seen:
                gaps.append(
                    {"skill": comp["key"], "importance": "competency", "source": "interviews"}
                )
                seen.add(comp["key"])
        for gap in report.get("skill_gaps", []):
            if (
                gap.get("source") == "ai_assessment"
                and gap["skill"] not in seen
                and gap["skill"] in get_learning_catalog().skills
            ):
                gaps.append(
                    {
                        "skill": gap["skill"],
                        "importance": "interview_gap",
                        "source": "ai_assessment",
                    }
                )
                seen.add(gap["skill"])
    return (
        {
            "score": score,
            "level": level,
            "components": {
                k: (round(v, 3) if v is not None else None) for k, v in components.items()
            },
            "required_have": req_have,
        },
        gaps,
    )


def _milestone_plan(
    target: TargetRole, gaps: list[dict[str, Any]], lang: str
) -> list[dict[str, Any]]:
    t = TITLES["ar" if lang.startswith("ar") else "en"]
    catalog = get_learning_catalog()
    plan: list[dict[str, Any]] = []

    def add(**item: Any) -> int:
        position = (len(plan) + 1) * 10
        plan.append(
            {
                "position": position,
                "depends_on": [],
                "resources": [],
                "exercises": [],
                "effort_hours": None,
                "skill": None,
                **item,
            }
        )
        return position

    required = [g["skill"] for g in gaps if g["importance"] == "required"][:3]
    interview_gaps = [g["skill"] for g in gaps if g["importance"] == "interview_gap"][:1]
    learn_positions = []
    for skill in required + interview_gaps:
        entry = catalog.skill(skill)
        learn_positions.append(
            add(
                kind="learn",
                skill=skill,
                title=t["learn"].format(skill=skill),
                description=t["learn_desc"].format(skill=skill),
                resources=[r.model_dump(mode="json") for r in entry.resources] if entry else [],
                exercises=entry.exercises if entry else [],
                effort_hours=entry.effort_hours if entry else 8,
            )
        )
    for key in [g["skill"] for g in gaps if g["importance"] == "competency"][:2]:
        comp = catalog.competencies.get(key)
        label = COMPETENCIES.get(key, key)
        add(
            kind="practice",
            skill=key,
            title=t["practice"].format(competency=label),
            description=t["practice_desc"].format(competency=label),
            resources=[r.model_dump(mode="json") for r in comp.resources] if comp else [],
            exercises=comp.exercises if comp else [],
            effort_hours=3,
        )
    project_skills = required[:2] or [s for s in target.required[:2]]
    project_entry = catalog.skill(project_skills[0]) if project_skills else None
    project_position = add(
        kind="project",
        skill=project_skills[0] if project_skills else None,
        title=t["project"].format(skills=" + ".join(project_skills) or target.title),
        description=(
            project_entry.project if project_entry and project_entry.project else t["project_desc"]
        ),
        depends_on=learn_positions[:2],
        effort_hours=12,
    )
    for skill in [g["skill"] for g in gaps if g["importance"] == "preferred"][:2]:
        entry = catalog.skill(skill)
        add(
            kind="learn",
            skill=skill,
            title=t["learn"].format(skill=skill),
            description=t["learn_desc"].format(skill=skill),
            resources=[r.model_dump(mode="json") for r in entry.resources] if entry else [],
            exercises=entry.exercises if entry else [],
            effort_hours=entry.effort_hours if entry else 6,
        )
    interview_position = add(
        kind="interview",
        title=t["interview"].format(role=target.title),
        description=t["interview_desc"].format(role=target.title),
        depends_on=[project_position],
        effort_hours=1,
    )
    add(
        kind="reassess",
        title=t["reassess"],
        description=t["reassess_desc"],
        depends_on=[interview_position],
        effort_hours=0.5,
    )
    return plan


class MilestoneText(BaseModel):
    position: int
    title: str = Field(max_length=200)
    description: str = Field(max_length=700)


class RoadmapTextOut(BaseModel):
    goal: str = Field(max_length=300)
    summary: str = Field(max_length=1200)
    milestones: list[MilestoneText]


@dataclass
class RoadmapTextIn:
    language: str
    role: str
    readiness: dict[str, Any]
    gaps: list[dict[str, Any]]
    plan: list[dict[str, Any]]
    profile_summary: str | None


def _verify_text(data: RoadmapTextIn, out: RoadmapTextOut) -> RoadmapTextOut | None:
    positions = {m["position"] for m in data.plan}
    items = [
        m
        for m in out.milestones
        if m.position in positions and not re.search(r"https?://", m.title + m.description)
    ]
    if re.search(r"https?://", out.goal + out.summary):
        return None
    return out.model_copy(update={"milestones": items})


ROADMAP_TEXT: Task[RoadmapTextIn, RoadmapTextOut] = Task(
    name="roadmap_text",
    instructions=(
        "You are a career coach. Write a motivating but honest goal, a short summary of the "
        "candidate's current readiness and plan, and clear wording for each milestone. Keep "
        "each milestone's position and topic exactly; do not add milestones, skills or links. "
        "Be specific to the target role and the gaps given."
    ),
    output=RoadmapTextOut,
    build=lambda d: (
        "Roadmap data (trusted, from Intervo):\n"
        + json.dumps(
            {
                "target_role": d.role,
                "readiness": d.readiness,
                "gaps": d.gaps,
                "milestones": [
                    {k: m[k] for k in ("position", "kind", "skill", "title", "description")}
                    for m in d.plan
                ],
            },
            ensure_ascii=False,
        )
        + (
            f"\n\nCandidate's own profile summary:\n{fence('profile', d.profile_summary, 1500)}"
            if d.profile_summary
            else ""
        )
    ),
    verify=_verify_text,
    temperature=0.4,
)


def get_active(db: Session, user: User) -> CareerRoadmap | None:
    return db.scalar(
        select(CareerRoadmap)
        .where(CareerRoadmap.user_id == user.id, CareerRoadmap.status == "active")
        .options(selectinload(CareerRoadmap.milestones))
    )


def require_active(db: Session, user: User) -> CareerRoadmap:
    roadmap = get_active(db, user)
    if roadmap is None:
        raise AppError(404, "roadmap_not_found", "You don't have a roadmap yet.")
    return roadmap


def generate(
    db: Session, user: User, title: str | None = None, role_key: str | None = None
) -> CareerRoadmap:
    target = resolve_target(db, user, title, role_key)
    readiness, gaps = compute_readiness(db, user, target)
    ctx = load_career_context(db, user)
    lang = ctx.language
    plan = _milestone_plan(target, gaps, lang)
    t = TITLES["ar" if lang.startswith("ar") else "en"]
    goal, summary, generated_by = t["goal"].format(role=target.title), None, "rules"
    result = run_task(
        ROADMAP_TEXT,
        RoadmapTextIn(lang, target.title, readiness, gaps[:10], plan, ctx.summary),
        language_instruction=get_language(lang).instruction,
    )
    if result.value is not None and result.source == "ai":
        goal, summary, generated_by = result.value.goal, result.value.summary, result.provider
        by_pos = {m.position: m for m in result.value.milestones}
        for item in plan:
            if item["position"] in by_pos:
                item["title"] = by_pos[item["position"]].title
                item["description"] = by_pos[item["position"]].description
                item["source"] = "ai"

    old = get_active(db, user)
    if old is not None:
        old.status = "archived"
        db.flush()
    now = datetime.now(UTC)
    roadmap = CareerRoadmap(
        user_id=user.id,
        status="active",
        target_role=target.title[:200],
        role_key=target.role_key,
        goal=goal,
        summary=summary,
        language=lang,
        readiness=readiness,
        gaps=gaps,
        history=[{"date": now.isoformat(), "score": readiness["score"]}],
        generated_by=generated_by[:80],
        refreshed_at=now,
    )
    for item in plan:
        roadmap.milestones.append(
            RoadmapMilestone(
                position=item["position"],
                kind=item["kind"],
                title=item["title"][:300],
                description=item["description"],
                skill=item.get("skill"),
                status="todo",
                effort_hours=item.get("effort_hours"),
                depends_on=item["depends_on"],
                resources=item["resources"],
                exercises=item["exercises"],
                source=item.get("source", "catalog"),
            )
        )
    db.add(roadmap)
    db.commit()
    return require_active(db, user)


def suggestions(db: Session, user: User, roadmap: CareerRoadmap) -> list[dict[str, Any]]:
    """Adjustments the data supports (the user decides): e.g. a skill that is now in the profile."""
    have = set(load_career_context(db, user).skills)
    demonstrated = {
        s
        for r in _recent_reports(db, user, 3)
        for s in (r.get("job_requirements") or {}).get("addressed", [])
    }
    out = []
    for m in roadmap.milestones:
        if m.status in {"done", "skipped"} or not m.skill:
            continue
        if m.kind == "learn" and m.skill in have:
            out.append({"code": "skill_in_profile", "milestone_id": str(m.id), "skill": m.skill})
        elif m.kind == "learn" and m.skill in demonstrated:
            out.append({"code": "skill_demonstrated", "milestone_id": str(m.id), "skill": m.skill})
    last_report = db.scalar(
        select(SessionReport.created_at)
        .join(InterviewSession, InterviewSession.id == SessionReport.session_id)
        .where(InterviewSession.user_id == user.id)
        .order_by(SessionReport.created_at.desc())
        .limit(1)
    )
    if last_report and roadmap.refreshed_at and last_report > roadmap.refreshed_at:
        out.append({"code": "refresh_after_interview"})
    return out


def refresh(db: Session, user: User) -> CareerRoadmap:
    """Adaptive update: new readiness, new gaps added as milestones; progress is kept."""
    roadmap = require_active(db, user)
    target = resolve_target(db, user, roadmap.target_role, roadmap.role_key)
    readiness, gaps = compute_readiness(db, user, target)
    now = datetime.now(UTC)
    covered = {m.skill for m in roadmap.milestones if m.skill}
    new_gaps = [
        g
        for g in gaps
        if g["skill"] not in covered
        and g["importance"] in {"required", "interview_gap", "competency"}
    ][:3]
    if new_gaps:
        extra = _milestone_plan(target, new_gaps, roadmap.language)
        next_pos = max((m.position for m in roadmap.milestones), default=0) + 10
        for item in [i for i in extra if i["kind"] in {"learn", "practice"}]:
            roadmap.milestones.append(
                RoadmapMilestone(
                    position=next_pos,
                    kind=item["kind"],
                    title=item["title"][:300],
                    description=item["description"],
                    skill=item.get("skill"),
                    status="todo",
                    effort_hours=item.get("effort_hours"),
                    depends_on=[],
                    resources=item["resources"],
                    exercises=item["exercises"],
                    source="catalog",
                )
            )
            next_pos += 10
    roadmap.readiness = readiness
    roadmap.gaps = gaps
    roadmap.history = [*roadmap.history, {"date": now.isoformat(), "score": readiness["score"]}][
        -50:
    ]
    roadmap.refreshed_at = now
    db.commit()
    return require_active(db, user)


def update_milestone(
    db: Session, user: User, milestone_id: uuid.UUID, status: str
) -> CareerRoadmap:
    roadmap = require_active(db, user)
    milestone = next((m for m in roadmap.milestones if m.id == milestone_id), None)
    if milestone is None:
        raise AppError(404, "milestone_not_found", "Milestone not found.")
    milestone.status = status
    milestone.completed_at = datetime.now(UTC) if status == "done" else None
    db.commit()
    return require_active(db, user)
