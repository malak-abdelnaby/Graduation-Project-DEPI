"""The curated learning catalogue (data/resources.yaml), validated at load time.

Reports and roadmaps only ever show resources from this file; no model writes links.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, HttpUrl

from app.nlp.skills import get_catalog
from app.questions.competencies import COMPETENCIES

CATALOG_FILE = Path(__file__).parent / "data" / "resources.yaml"
DEFAULT_EFFORT_HOURS = 8


class Resource(BaseModel):
    title: str
    url: HttpUrl
    type: Literal["docs", "course", "book", "article", "practice"]


class SkillEntry(BaseModel):
    effort_hours: float = Field(default=DEFAULT_EFFORT_HOURS, gt=0, le=200)
    resources: list[Resource] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    project: str | None = None


class CompetencyEntry(BaseModel):
    title: str
    resources: list[Resource] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)


class LearningCatalog(BaseModel):
    version: str
    skills: dict[str, SkillEntry]
    competencies: dict[str, CompetencyEntry]

    def skill(self, name: str) -> SkillEntry | None:
        return self.skills.get(name)

    def resources_for(self, name: str) -> list[dict[str, str]]:
        entry = self.skills.get(name)
        return [r.model_dump(mode="json") for r in entry.resources] if entry else []


@lru_cache
def get_learning_catalog() -> LearningCatalog:
    data = yaml.safe_load(CATALOG_FILE.read_text(encoding="utf-8"))
    catalog = LearningCatalog.model_validate(data)
    taxonomy = get_catalog()
    unknown = [s for s in catalog.skills if s not in taxonomy.skills]
    if unknown:
        raise ValueError(f"resources.yaml: skills not in taxonomy: {unknown}")
    bad = [c for c in catalog.competencies if c not in COMPETENCIES]
    if bad:
        raise ValueError(f"resources.yaml: unknown competencies: {bad}")
    return catalog
