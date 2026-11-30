"""Shapes for job targets and their analysis."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Seniority = Literal["intern", "junior", "mid", "senior", "lead"]


class JobAnalysis(BaseModel):
    """What Intervo understood from a job description (or a predefined role)."""

    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    # Skills mentioned without a clear "required" or "nice to have" signal.
    mentioned_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    seniority: Seniority | None = None
    seniority_evidence: str | None = None
    min_years: int | None = None
    competencies: list[str] = Field(default_factory=list)
    # The predefined role whose skills overlap most; used to pick relevant questions.
    closest_role_key: str | None = None
    closest_role_reason: str | None = None
    notes: list[str] = Field(default_factory=list)

    @property
    def all_skills(self) -> list[str]:
        return self.required_skills + self.preferred_skills + self.mentioned_skills


class JobCreate(BaseModel):
    """Either paste a description (with an optional title) or choose a predefined role."""

    role_key: str | None = Field(default=None, max_length=50)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=20_000)

    @model_validator(mode="after")
    def _one_source(self) -> "JobCreate":
        has_text = bool(self.description and self.description.strip())
        if bool(self.role_key) == has_text:
            raise ValueError("Provide either role_key or description, not both.")
        if has_text and len(self.description.strip()) < 100:  # type: ignore[union-attr]
            raise ValueError("The job description is too short (at least 100 characters).")
        return self


class SkillMatch(BaseModel):
    skill: str
    importance: Literal["required", "preferred", "mentioned"]
    found_in_cv: bool


class CvComparison(BaseModel):
    """CV ↔ job comparison. 'Not found in CV' never means 'the candidate lacks it'."""

    has_cv: bool
    matches: list[SkillMatch]
    required_found: int
    required_total: int


class JobOut(BaseModel):
    id: uuid.UUID
    title: str
    source: Literal["pasted", "predefined"]
    role_key: str | None
    description: str | None
    analysis: JobAnalysis
    analysis_version: str
    created_at: datetime


class JobDetailOut(JobOut):
    comparison: CvComparison


class RoleOut(BaseModel):
    key: str
    title: str
    summary: str
    required_skills: list[str]
    preferred_skills: list[str]
    competencies: list[str]
