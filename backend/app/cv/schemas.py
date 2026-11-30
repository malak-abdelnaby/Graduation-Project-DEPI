"""Shapes of CV data.

- `CvProfileData`: the structured facts used to personalise interviews, job matching and
  roadmaps. The parser (and, when available, the local AI model) fills it, and the user
  can then correct every field (it is "reviewable").
- `CvExtraction`: what was extracted, plus how reliable each field is (`field_confidence`)
  and where it came from (`field_sources`: rules, ai, or both).

CV-derived facts are kept separate from what the candidate *wants* (career preferences in
`candidate_profiles`) and from what interviews show (evaluations), so each keeps its
provenance.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.nlp.skills import get_catalog
from app.nlp.text import clean_snippet, dedupe

Confidence = Literal["high", "medium", "low"]
FieldSource = Literal["rules", "ai", "ai+rules", "user"]
Seniority = Literal["intern", "junior", "mid", "senior", "lead"]
RemotePreference = Literal["remote", "hybrid", "onsite", "flexible"]
AnalysisStatus = Literal["rules_only", "ai_pending", "ai_completed", "ai_failed"]

_DATE_TEXT = r"^(?:(?:19|20)\d{2}(?:-(?:0[1-9]|1[0-2]))?|present)$"


def _tidy(items: list[str], length: int, limit: int) -> list[str]:
    return dedupe([clean_snippet(i, length) for i in items if i and i.strip()], limit=limit)


class ExperienceEntry(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    company: str | None = Field(default=None, max_length=150)
    start: str | None = Field(default=None, pattern=_DATE_TEXT)  # "2021" or "2021-03"
    end: str | None = Field(default=None, pattern=_DATE_TEXT)  # or "present"
    location: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=600)

    @field_validator("title", "company", "location", "description")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        return clean_snippet(value, 600) if value and value.strip() else None


class EducationEntry(BaseModel):
    degree: str = Field(min_length=1, max_length=150)
    institution: str | None = Field(default=None, max_length=150)
    field_of_study: str | None = Field(default=None, max_length=120)
    end_year: int | None = Field(default=None, ge=1950, le=2100)

    @field_validator("degree", "institution", "field_of_study")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        return clean_snippet(value, 150) if value and value.strip() else None


class CvProfileData(BaseModel):
    # ---- original fields (release 1) ----
    skills: list[str] = Field(default_factory=list, max_length=80)
    job_titles: list[str] = Field(default_factory=list, max_length=15)
    education: list[str] = Field(default_factory=list, max_length=10)
    projects: list[str] = Field(default_factory=list, max_length=10)
    years_experience: float | None = Field(default=None, ge=0, le=60)
    # ---- career profile fields (platform v2); all optional so old rows stay valid ----
    full_name: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=1200)
    soft_skills: list[str] = Field(default_factory=list, max_length=20)
    # Technical skills that aren't in the taxonomy (kept as free text, never matched exactly).
    other_skills: list[str] = Field(default_factory=list, max_length=40)
    experience: list[ExperienceEntry] = Field(default_factory=list, max_length=15)
    education_details: list[EducationEntry] = Field(default_factory=list, max_length=10)
    certifications: list[str] = Field(default_factory=list, max_length=15)
    languages: list[str] = Field(default_factory=list, max_length=10)
    industries: list[str] = Field(default_factory=list, max_length=10)
    achievements: list[str] = Field(default_factory=list, max_length=10)
    career_interests: list[str] = Field(default_factory=list, max_length=10)
    preferred_locations: list[str] = Field(default_factory=list, max_length=10)
    remote_preference: RemotePreference | None = None
    seniority: Seniority | None = None

    @field_validator("skills")
    @classmethod
    def _known_skills_only(cls, skills: list[str]) -> list[str]:
        # Skills must come from the taxonomy so they can be compared with job requirements.
        catalog = get_catalog()
        unknown = [s for s in skills if catalog.canonical(s) is None]
        if unknown:
            raise ValueError(f"Unknown skills: {', '.join(unknown[:5])}. Pick from the list.")
        return dedupe([catalog.canonical(s) or s for s in skills], limit=80)

    @field_validator("job_titles", "education", "projects")
    @classmethod
    def _tidy_lines(cls, items: list[str]) -> list[str]:
        return _tidy(items, 150, 15)

    @field_validator(
        "soft_skills",
        "other_skills",
        "certifications",
        "languages",
        "industries",
        "career_interests",
        "preferred_locations",
    )
    @classmethod
    def _tidy_short(cls, items: list[str]) -> list[str]:
        return _tidy(items, 80, 40)

    @field_validator("achievements")
    @classmethod
    def _tidy_long(cls, items: list[str]) -> list[str]:
        return _tidy(items, 300, 10)

    @field_validator("full_name", "summary")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class CvExtraction(CvProfileData):
    sections_found: list[str] = Field(default_factory=list)
    # Plain-language notes about what the parser couldn't do or had to guess.
    notes: list[str] = Field(default_factory=list)
    years_experience_method: str | None = None
    # Platform v2: per-field reliability and provenance.
    field_confidence: dict[str, Confidence] = Field(default_factory=dict)
    field_sources: dict[str, FieldSource] = Field(default_factory=dict)
    analysis_status: AnalysisStatus = "rules_only"
    ai_provider: str | None = None
    # Fields the AI suggested but the user had already edited (shown as suggestions).
    suggestions: dict[str, object] = Field(default_factory=dict)


class CvOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    file_type: str
    size_bytes: int
    uploaded_at: datetime
    extraction_version: str
    analysis_method: str
    language: str | None
    file_retained: bool
    extracted: CvExtraction
    reviewed: CvProfileData
