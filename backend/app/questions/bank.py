"""The curated question bank: loading and validating `bank/*.yaml`.

Why curated questions? Reference answers and rubrics need to be trustworthy, and the ML
model (Phase 4) compares answers against reference answers. See
docs/decisions/0007-curated-question-bank.md.

Every file is validated against the schema below when the app starts, and by a test,
so a typo in a skill name or a missing reference answer is caught immediately.
"""

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from app.jobs.analysis import get_roles
from app.nlp.skills import get_catalog
from app.questions.competencies import COMPETENCIES

BANK_DIR = Path(__file__).parent / "bank"
SENIORITY_LEVELS = ("intern", "junior", "mid", "senior", "lead")
QuestionType = Literal["technical", "behavioral", "situational", "problem_solving", "hr"]


class RubricPoint(BaseModel):
    """One thing a good answer should cover.

    `text` completes the sentence "Could you also cover ...?", which is how follow-up
    questions are phrased. `keywords` are lower-case words or phrases whose presence
    suggests the point was covered (a simple, explainable check, not a judgement of quality).
    """

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    text: str = Field(min_length=5, max_length=200)
    keywords: list[str] = Field(min_length=1)

    @field_validator("keywords")
    @classmethod
    def _lowercase(cls, keywords: list[str]) -> list[str]:
        return [k.lower().strip() for k in keywords]


class BankQuestion(BaseModel):
    id: str = Field(pattern=r"^[a-z]{2,4}-\d{3}$")
    type: QuestionType
    roles: list[str] = Field(min_length=1)
    seniority: list[str] = Field(default_factory=lambda: list(SENIORITY_LEVELS))
    competencies: list[str] = Field(min_length=1)
    skills: list[str] = Field(default_factory=list)
    text: str = Field(min_length=15)
    reference_answer: str | None = None
    rubric_points: list[RubricPoint] = Field(min_length=2)

    @model_validator(mode="after")
    def _check_references(self) -> "BankQuestion":
        role_keys = set(get_roles()) | {"any"}
        if bad := [r for r in self.roles if r not in role_keys]:
            raise ValueError(f"{self.id}: unknown roles {bad}")
        if bad := [c for c in self.competencies if c not in COMPETENCIES]:
            raise ValueError(f"{self.id}: unknown competencies {bad}")
        if bad := [s for s in self.seniority if s not in SENIORITY_LEVELS]:
            raise ValueError(f"{self.id}: unknown seniority {bad}")
        catalog = get_catalog()
        if bad := [s for s in self.skills if s not in catalog.skills]:
            raise ValueError(f"{self.id}: skills not in taxonomy {bad}")
        if self.type == "technical" and not self.reference_answer:
            raise ValueError(f"{self.id}: technical questions need a reference_answer")
        if len({p.id for p in self.rubric_points}) != len(self.rubric_points):
            raise ValueError(f"{self.id}: duplicate rubric point ids")
        return self


@dataclass(frozen=True)
class QuestionBank:
    questions: dict[str, BankQuestion]
    version: str  # changes whenever any bank file changes


@lru_cache
def get_bank() -> QuestionBank:
    files = sorted(BANK_DIR.glob("*.yaml"))
    digest = hashlib.sha256()
    questions: dict[str, BankQuestion] = {}
    for path in files:
        content = path.read_bytes()
        digest.update(path.name.encode() + content)
        for item in yaml.safe_load(content) or []:
            question = BankQuestion.model_validate(item)
            if question.id in questions:
                raise ValueError(f"Duplicate question id {question.id} in {path.name}")
            questions[question.id] = question
    return QuestionBank(questions=questions, version=f"bank-{digest.hexdigest()[:12]}")
