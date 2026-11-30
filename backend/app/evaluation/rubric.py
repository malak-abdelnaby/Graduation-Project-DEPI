"""Rubric keyword coverage: a deterministic (layer 1) metric.

For each rubric point we check whether the answer contains at least one of its keywords.
It's deliberately simple and fully explainable. It is NOT a judgement of answer quality:
an answer can mention a keyword and still be wrong, or explain a point in different words
and be missed. Phase 5 adds semantic (NLP) similarity and the ML model on top.
See docs/decisions/0008-scoring-contract.md.

Matching rules:
- case-insensitive;
- a keyword must match at the start of a word, so the stem "invalidat" matches both
  "invalidate" and "invalidation", but "dom" doesn't match inside "random";
- keywords of 3 characters or fewer must match a whole word ("em" doesn't match "them").
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any


@lru_cache(maxsize=4096)
def _keyword_pattern(keyword: str) -> re.Pattern[str]:
    escaped = re.escape(keyword.lower())
    end = r"(?![a-z0-9])" if len(keyword) <= 3 else ""
    return re.compile(rf"(?<![a-z0-9]){escaped}{end}")


@dataclass(frozen=True)
class PointCoverage:
    id: str
    text: str
    covered: bool
    matched_keyword: str | None


@dataclass(frozen=True)
class RubricCoverage:
    points: list[PointCoverage]

    @property
    def covered_count(self) -> int:
        return sum(p.covered for p in self.points)

    @property
    def ratio(self) -> float:
        return self.covered_count / len(self.points) if self.points else 0.0

    @property
    def missing(self) -> list[PointCoverage]:
        return [p for p in self.points if not p.covered]


def rubric_coverage(answer: str, rubric_points: list[dict[str, Any]]) -> RubricCoverage:
    text = " ".join(answer.lower().split())
    results = []
    for point in rubric_points:
        match = next((k for k in point["keywords"] if _keyword_pattern(k).search(text)), None)
        results.append(PointCoverage(point["id"], point["text"], match is not None, match))
    return RubricCoverage(results)
