"""The interview session state machine: the only place a session's status changes.

    draft ──start──> in_progress ──last answer──> completed
      │                   │
      └──abandon──> abandoned <──abandon / 7 days inactive──┘

Keeping every allowed transition in one table makes the rules easy to read and test,
and any other change is rejected with 409 Conflict.
"""

from datetime import UTC, datetime, timedelta

from app.core.errors import AppError
from app.interviews.models import InterviewSession

ALLOWED: dict[str, set[str]] = {
    "draft": {"in_progress", "abandoned"},
    "in_progress": {"completed", "abandoned"},
    "completed": set(),
    "abandoned": set(),
}
INACTIVITY_LIMIT = timedelta(days=7)


def transition(session: InterviewSession, new_status: str) -> None:
    if new_status not in ALLOWED[session.status]:
        raise AppError(
            409,
            "invalid_state_transition",
            f"This interview is {session.status.replace('_', ' ')} and can't be "
            f"moved to {new_status.replace('_', ' ')}.",
        )
    now = datetime.now(UTC)
    session.status = new_status
    session.last_activity_at = now
    if new_status == "in_progress":
        session.started_at = now
    if new_status in {"completed", "abandoned"}:
        session.ended_at = now


def expire_if_inactive(session: InterviewSession) -> bool:
    """Mark an unfinished session abandoned after 7 days without activity. True if changed."""
    if session.status in {"draft", "in_progress"} and (
        datetime.now(UTC) - session.last_activity_at > INACTIVITY_LIMIT
    ):
        transition(session, "abandoned")
        return True
    return False
