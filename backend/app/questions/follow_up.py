"""Rule-based follow-up questions.

After a main question is answered, we check rubric keyword coverage (a deterministic
metric, app/evaluation/rubric.py). If the answer covered less than half of the key points,
we ask ONE follow-up about the first missing point, as a real interviewer might. Follow-ups
never get follow-ups of their own.

This is a simple rule, and it can misfire: an answer may cover a point in words that
aren't in the keyword list. The follow-up is phrased as an invitation, not as "you were wrong".
"""

from dataclasses import dataclass

from app.evaluation.rubric import RubricCoverage, rubric_coverage

COVERAGE_THRESHOLD = 0.5


@dataclass(frozen=True)
class FollowUp:
    text: str
    rubric_point: dict[str, object]
    reason: str


def plan_follow_up(answer: str, rubric_points: list[dict[str, object]]) -> FollowUp | None:
    coverage: RubricCoverage = rubric_coverage(answer, rubric_points)  # type: ignore[arg-type]
    if not coverage.points or coverage.ratio >= COVERAGE_THRESHOLD or not coverage.missing:
        return None
    missing = coverage.missing[0]
    point = next(p for p in rubric_points if p["id"] == missing.id)
    return FollowUp(
        text=f"Thanks. Let's go one step further: could you also cover {missing.text}?",
        rubric_point=point,
        reason=(
            f"Follow-up: a keyword check found {coverage.covered_count} of "
            f"{len(coverage.points)} key points in your answer, so we asked about one that "
            "seemed to be missing. (This check only looks for key words; it can miss points "
            "you made in other words.)"
        ),
    )
