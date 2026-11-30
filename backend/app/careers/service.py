"""The career profile: CV facts + stated preferences, and how complete it is.

Other features (job matching, roadmaps, interview personalisation, the assistant) read the
profile through `load_career_context`, which returns only the fields they need.
"""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.careers.schemas import CareerPreferences, CareerProfileOut, CompletenessItem
from app.core.errors import AppError
from app.cv.schemas import CvProfileData
from app.cv.service import get_cv
from app.profiles.models import CandidateProfile


def get_profile_row(db: Session, user: User) -> CandidateProfile:
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    if profile is None:
        raise AppError(404, "profile_not_found", "Profile not found.")
    return profile


def preferences_of(profile: CandidateProfile) -> CareerPreferences:
    try:
        return CareerPreferences.model_validate(profile.career_preferences or {})
    except ValueError:
        return CareerPreferences()


def completeness(
    cv: CvProfileData | None, prefs: CareerPreferences, profile: CandidateProfile
) -> list[CompletenessItem]:
    has_target = bool(prefs.target_roles or prefs.target_role_key or profile.target_role)
    checks = [
        ("cv_uploaded", cv is not None, 20),
        ("cv_skills", bool(cv and len(cv.skills) + len(cv.other_skills) >= 5), 15),
        ("cv_experience", bool(cv and (cv.experience or cv.job_titles)), 15),
        ("cv_education", bool(cv and (cv.education_details or cv.education)), 10),
        ("cv_summary", bool(cv and cv.summary), 5),
        ("target_role", has_target, 15),
        ("location_or_remote", bool(prefs.locations or prefs.remote_preference), 10),
        (
            "seniority",
            bool(profile.seniority or prefs.desired_seniority or (cv and cv.seniority)),
            5,
        ),
        ("languages", bool(cv and cv.languages), 5),
    ]
    return [CompletenessItem(key=k, done=d, weight=w) for k, d, w in checks]


def get_career_profile(db: Session, user: User) -> CareerProfileOut:
    profile = get_profile_row(db, user)
    cv_row = get_cv(db, user)
    cv = CvProfileData.model_validate(cv_row.reviewed) if cv_row else None
    prefs = preferences_of(profile)
    items = completeness(cv, prefs, profile)
    total = sum(i.weight for i in items)
    return CareerProfileOut(
        display_name=profile.display_name,
        preferred_language=profile.preferred_language,  # type: ignore[arg-type]
        preferences=prefs,
        has_cv=cv is not None,
        cv=cv,
        completeness=round(100 * sum(i.weight for i in items if i.done) / total),
        completeness_items=items,
    )


def update_preferences(db: Session, user: User, prefs: CareerPreferences) -> CareerProfileOut:
    profile = get_profile_row(db, user)
    profile.career_preferences = prefs.model_dump(mode="json")
    if prefs.target_roles and not profile.target_role:
        profile.target_role = prefs.target_roles[0][:150]
    db.commit()
    return get_career_profile(db, user)


def update_language(db: Session, user: User, language: str) -> None:
    profile = get_profile_row(db, user)
    profile.preferred_language = language
    db.commit()


@dataclass
class CareerContext:
    """The minimum other features need to know about a candidate (no names, no contact)."""

    target_roles: list[str]
    target_role_key: str | None
    seniority: str | None
    years_experience: float | None
    skills: list[str]
    other_skills: list[str]
    job_titles: list[str]
    summary: str | None
    industries: list[str]
    locations: list[str]
    remote_preference: str | None
    employment_types: list[str]
    language: str
    certifications: list[str] = field(default_factory=list)
    interests: list[str] = field(default_factory=list)

    @property
    def primary_role(self) -> str | None:
        return (
            self.target_roles[0]
            if self.target_roles
            else (self.job_titles[0] if self.job_titles else None)
        )


def load_career_context(db: Session, user: User) -> CareerContext:
    profile = get_profile_row(db, user)
    prefs = preferences_of(profile)
    cv_row = get_cv(db, user)
    cv = CvProfileData.model_validate(cv_row.reviewed) if cv_row else CvProfileData()
    roles = prefs.target_roles or ([profile.target_role] if profile.target_role else [])
    return CareerContext(
        target_roles=roles,
        target_role_key=prefs.target_role_key,
        seniority=prefs.desired_seniority or profile.seniority or cv.seniority,
        years_experience=cv.years_experience,
        skills=cv.skills,
        other_skills=cv.other_skills,
        job_titles=cv.job_titles,
        summary=cv.summary,
        industries=prefs.industries or cv.industries,
        locations=prefs.locations or cv.preferred_locations,
        remote_preference=prefs.remote_preference or cv.remote_preference,
        employment_types=list(prefs.employment_types),
        language=profile.preferred_language,
        certifications=cv.certifications,
        interests=prefs.interests or cv.career_interests,
    )
