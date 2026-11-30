"""The unified career dashboard: GET /api/dashboard.

One call that gathers what the dashboard shows from every feature. Insights are computed
by fixed rules from the user's own data and returned as codes + parameters (the UI words
them in the user's language), so no statistic is ever invented.
"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.careers.service import get_career_profile
from app.db.session import get_db
from app.evaluation.models import SessionReport
from app.interviews.models import InterviewSession
from app.recommendations.models import JobApplication
from app.recommendations.service import recommendations
from app.reports.progress import get_progress
from app.roadmaps.models import CareerRoadmap

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _insights(
    profile: Any,
    reports: list[dict[str, Any]],
    progress: Any,
    roadmap: CareerRoadmap | None,
    apps: dict[str, int],
    strong_matches: int,
    interviews_total: int,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if interviews_total == 0:
        out.append({"code": "no_interviews", "tone": "info"})
    ai = progress.ai_trend
    if len(ai) >= 2:
        delta = ai[-1].value - ai[-2].value
        if abs(delta) >= 5:
            out.append(
                {
                    "code": "ai_score_improved" if delta > 0 else "ai_score_dropped",
                    "tone": "success" if delta > 0 else "warning",
                    "delta": round(delta),
                    "latest": round(ai[-1].value),
                }
            )
    cov = progress.coverage_trend
    if len(cov) >= 2 and abs(cov[-1].value - cov[-2].value) >= 0.1:
        delta = cov[-1].value - cov[-2].value
        out.append(
            {
                "code": "coverage_improved" if delta > 0 else "coverage_dropped",
                "tone": "success" if delta > 0 else "warning",
                "delta": round(100 * delta),
            }
        )
    for comp in progress.competencies:
        if comp.latest is not None and comp.sessions >= 2 and comp.latest - comp.average >= 0.1:
            out.append({"code": "competency_improving", "tone": "success", "competency": comp.key})
            break
    if roadmap:
        missing = [g["skill"] for g in roadmap.gaps if g.get("importance") == "required"]
        if missing:
            out.append(
                {
                    "code": "missing_required_skills",
                    "tone": "warning",
                    "count": len(missing),
                    "skills": missing[:3],
                    "role": roadmap.target_role,
                }
            )
    if profile.completeness < 70:
        out.append(
            {
                "code": "profile_incomplete",
                "tone": "info",
                "completeness": profile.completeness,
                "missing": [i.key for i in profile.completeness_items if not i.done][:3],
            }
        )
    weakest = progress.ai_dimensions[-1] if progress.ai_dimensions else None
    if weakest and weakest["score"] < 50 and (apps.get("saved", 0) + apps.get("applied", 0)) > 0:
        out.append(
            {
                "code": "practice_before_applying",
                "tone": "warning",
                "dimension": weakest["key"],
                "score": weakest["score"],
            }
        )
    if strong_matches:
        out.append({"code": "strong_matches", "tone": "success", "count": strong_matches})
    latest_voice = next((r.get("voice") for r in reports if r.get("voice")), None)
    if latest_voice and latest_voice.get("pace"):
        pace = max(latest_voice["pace"], key=latest_voice["pace"].get)
        if pace != "typical":
            out.append(
                {
                    "code": "voice_pace",
                    "tone": "info",
                    "pace": pace,
                    "wpm": latest_voice.get("words_per_minute"),
                }
            )
    return out[:6]


@router.get("")
def dashboard(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    profile = get_career_profile(db, user)
    progress = get_progress(db, user)
    sessions = db.execute(
        select(InterviewSession, SessionReport)
        .outerjoin(SessionReport, SessionReport.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == user.id)
        .order_by(InterviewSession.created_at.desc())
        .limit(6)
    ).all()
    recent = []
    reports: list[dict[str, Any]] = []
    for session, report in sessions:
        content = report.content if report else {}
        if report:
            reports.append(content)
        recent.append(
            {
                "id": str(session.id),
                "job_title": session.job_title,
                "status": session.status,
                "interview_type": session.interview_type,
                "mode": session.mode,
                "language": session.language,
                "created_at": session.created_at.isoformat(),
                "ai_overall": (content.get("ai_scores") or {}).get("overall"),
                "rubric_coverage": (content.get("overview") or {}).get("rubric_coverage"),
                "readiness": (content.get("readiness") or {}).get("level"),
                "has_report": report is not None,
            }
        )
    roadmap = db.scalar(
        select(CareerRoadmap)
        .where(CareerRoadmap.user_id == user.id, CareerRoadmap.status == "active")
        .options(selectinload(CareerRoadmap.milestones))
    )
    apps = dict(
        db.execute(
            select(JobApplication.status, func.count())
            .where(JobApplication.user_id == user.id)
            .group_by(JobApplication.status)
        ).all()
    )
    top = recommendations(db, user, {}, page=1, page_size=3)
    cv = profile.cv
    return {
        "profile": {
            "display_name": profile.display_name,
            "completeness": profile.completeness,
            "missing": [i.key for i in profile.completeness_items if not i.done],
            "has_cv": profile.has_cv,
            "target_roles": profile.preferences.target_roles,
            "seniority": profile.preferences.desired_seniority or (cv.seniority if cv else None),
            "years_experience": cv.years_experience if cv else None,
            "skills": (cv.skills[:14] if cv else []),
            "skills_total": (len(cv.skills) + len(cv.other_skills)) if cv else 0,
            "experience_count": len(cv.experience) if cv else 0,
            "education": [e.degree for e in cv.education_details][:2]
            if cv and cv.education_details
            else (cv.education[:2] if cv else []),
            "certifications": cv.certifications[:3] if cv else [],
            "projects": cv.projects[:3] if cv else [],
        },
        "readiness": {
            "score": roadmap.readiness.get("score"),
            "level": roadmap.readiness.get("level"),
            "target_role": roadmap.target_role,
            "history": roadmap.history[-10:],
        }
        if roadmap
        else None,
        "interviews": {
            "counts": progress.counts,
            "recent": recent,
            "ai_trend": [p.model_dump(mode="json") for p in progress.ai_trend[-10:]],
            "coverage_trend": [p.model_dump(mode="json") for p in progress.coverage_trend[-10:]],
            "ai_dimensions": progress.ai_dimensions,
            "competencies": [c.model_dump() for c in progress.competencies[:8]],
            "pending_reports": progress.pending_reports,
        },
        "jobs": {
            "applications": apps,
            "top": [i.model_dump(mode="json") for i in top.items],
            "total_matches": top.total,
            "refreshing": top.refreshing,
            "needs_profile": top.needs_profile,
        },
        "roadmap": {
            "progress": {
                "done": sum(1 for m in roadmap.milestones if m.status == "done"),
                "total": len(roadmap.milestones),
            },
            "next": [
                {
                    "id": str(m.id),
                    "title": m.title,
                    "kind": m.kind,
                    "status": m.status,
                    "skill": m.skill,
                }
                for m in roadmap.milestones
                if m.status not in {"done", "skipped"}
            ][:3],
            "gaps": [g["skill"] for g in roadmap.gaps[:6]],
        }
        if roadmap
        else None,
        "insights": _insights(
            profile,
            reports,
            progress,
            roadmap,
            apps,
            top.facets.get("band", {}).get("strong", 0),
            sum(progress.counts.values()),
        ),
    }
