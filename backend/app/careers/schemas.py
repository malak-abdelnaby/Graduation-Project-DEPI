"""Career preferences (what the candidate wants) and the assembled career profile."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.cv.schemas import CvProfileData
from app.nlp.text import clean_snippet, dedupe

RemotePreference = Literal["remote", "hybrid", "onsite", "flexible"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "freelance"]
LanguageCode = Literal["en", "ar", "ar-EG"]
Seniority = Literal["intern", "junior", "mid", "senior", "lead"]


def _tidy(items: list[str], limit: int) -> list[str]:
    return dedupe([clean_snippet(i, 100) for i in items if i and i.strip()], limit=limit)


class CareerPreferences(BaseModel):
    target_roles: list[str] = Field(default_factory=list, max_length=5)
    target_role_key: str | None = Field(default=None, max_length=50)  # a predefined role, if any
    locations: list[str] = Field(default_factory=list, max_length=10)
    remote_preference: RemotePreference | None = None
    employment_types: list[EmploymentType] = Field(default_factory=list, max_length=5)
    industries: list[str] = Field(default_factory=list, max_length=10)
    interests: list[str] = Field(default_factory=list, max_length=10)
    desired_seniority: Seniority | None = None
    salary_min: int | None = Field(default=None, ge=0, le=10_000_000)
    salary_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    open_to_relocation: bool = False

    @field_validator("target_roles", "locations", "industries", "interests")
    @classmethod
    def _clean(cls, items: list[str]) -> list[str]:
        return _tidy(items, 10)


class CompletenessItem(BaseModel):
    key: str  # stable code the UI translates, e.g. "cv_skills"
    done: bool
    weight: int


class CareerProfileOut(BaseModel):
    display_name: str
    preferred_language: LanguageCode
    preferences: CareerPreferences
    has_cv: bool
    cv: CvProfileData | None
    completeness: int  # 0-100, weighted share of completed items
    completeness_items: list[CompletenessItem]


class LanguageUpdate(BaseModel):
    preferred_language: LanguageCode
