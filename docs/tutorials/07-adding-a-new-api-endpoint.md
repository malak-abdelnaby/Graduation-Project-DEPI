# Tutorial 07: Adding a new API endpoint

## Learning objectives

- Follow Intervo's router → service → schema pattern.
- Keep data private by always filtering on the logged-in user.
- Prove the endpoint works with an automated test, including an authorisation test.

## Prerequisites

- Intervo running ([Tutorial 01](01-first-time-setup.md)).
- You've read [API_GUIDE.md](../API_GUIDE.md) sections 3 and 5.

## What we'll build

`GET /api/interviews/stats`: how many interviews you have, by status:

```json
{"total": 3, "by_status": {"draft": 0, "in_progress": 1, "completed": 2, "abandoned": 0}}
```

## Relevant files

| File | Role |
|---|---|
| [`backend/app/interviews/schemas.py`](../../backend/app/interviews/schemas.py) | Response shape |
| [`backend/app/interviews/service.py`](../../backend/app/interviews/service.py) | Business logic and database query |
| [`backend/app/interviews/router.py`](../../backend/app/interviews/router.py) | The HTTP route |
| `backend/tests/test_interview_stats.py` | New test file |

## Steps

### 1. Describe the response (schema)

Add to the end of `backend/app/interviews/schemas.py`:

```python
class InterviewStats(BaseModel):
    total: int
    by_status: dict[Status, int]
```

`Status` is already defined in that file as the four allowed states, so the API docs will list exactly those keys.

### 2. Write the logic (service)

Add to `backend/app/interviews/service.py`:

```python
def interview_stats(db: Session, user: User) -> InterviewStats:
    rows = db.execute(
        select(InterviewSession.status, func.count())
        .where(InterviewSession.user_id == user.id)  # only this user's interviews!
        .group_by(InterviewSession.status)
    ).all()
    counts = {status: 0 for status in ("draft", "in_progress", "completed", "abandoned")}
    counts.update({status: count for status, count in rows})
    return InterviewStats(total=sum(counts.values()), by_status=counts)  # type: ignore[arg-type]
```

and update the imports at the top of the file:

```python
from sqlalchemy import func, select
...
from app.interviews.schemas import (
    ...
    InterviewStats,
    ...
)
```

The `.where(InterviewSession.user_id == user.id)` line is the most important one. Without it, everyone would see everyone's numbers.

### 3. Add the route (router)

In `backend/app/interviews/router.py`, add the route **above** `@router.get("/{interview_id}")`. FastAPI matches routes in order, and `/{interview_id}` would otherwise try to read "stats" as an interview ID:

```python
@router.get("/stats", response_model=InterviewStats)
def interview_stats(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InterviewStats:
    """How many interviews you have, by status."""
    return service.interview_stats(db, user)
```

and add `InterviewStats` to the import from `app.interviews.schemas`.

`Depends(get_current_user)` makes the endpoint require a login: without a valid cookie, FastAPI returns `401` before your function runs.

### 4. Test it

Create `backend/tests/test_interview_stats.py`:

```python
from fastapi.testclient import TestClient

from tests.conftest import CSRF, register


def test_stats_count_only_my_interviews(client: TestClient) -> None:
    register(client)
    job = client.post("/api/jobs", json={"role_key": "general"}, headers=CSRF).json()
    client.post("/api/interviews", headers=CSRF,
                json={"job_id": job["id"], "interview_type": "behavioral", "num_questions": 3})

    stats = client.get("/api/interviews/stats").json()
    assert stats == {"total": 1, "by_status": {
        "draft": 1, "in_progress": 0, "completed": 0, "abandoned": 0}}

    from app.main import app
    with TestClient(app) as other:
        register(other, email="grace@example.com")
        assert other.get("/api/interviews/stats").json()["total"] == 0


def test_stats_require_login(client: TestClient) -> None:
    assert client.get("/api/interviews/stats").status_code == 401
```

Run the tests:

```bash
docker compose --profile test run --rm --build backend-test pytest tests/test_interview_stats.py
```

### 5. Use it from the frontend

Add a typed function to the `api` object in `frontend/src/lib/api.ts`:

```ts
interviewStats: () =>
  apiFetch<{ total: number; by_status: Record<InterviewStatus, number> }>("/interviews/stats"),
```

### 6. Rebuild and try it

```bash
docker compose up --build -d --wait
```

Log in in the browser, then open http://localhost:3000/api/interviews/stats.

## Expected behaviour

- The test run ends with `2 passed`.
- The browser shows your counts as JSON. In a private window (logged out), it shows a `401` error.
- `/api/docs` lists the new endpoint with its response schema.

## Troubleshooting

| Problem | Cause |
|---|---|
| `422` with "Input should be a valid UUID" | The route is below `/{interview_id}`, so FastAPI tried to parse "stats" as an ID. Move it up. |
| `NameError: InterviewStats` | A missing import in `service.py` or `router.py`. |
| Tests still see the old code | Use `--build` so the test image includes your changes. |
| mypy complains about `by_status` | Keep the `# type: ignore[arg-type]`: the dict keys are plain strings, and mypy can't prove they're valid `Status` values. |

## Exercise

Add `"last_completed_at"`: the `ended_at` of your most recently completed interview, or `null`. Write a test for both cases.

## Verify completion

`ruff check .`, `mypy app` and your two tests pass:

```bash
docker compose --profile test run --rm --build backend-test sh -c "ruff check . && mypy app && pytest tests/test_interview_stats.py"
```

> This tutorial's code was applied to the Phase 3 codebase and its tests were run successfully before publishing. The change was then removed again, so the endpoint is *not* part of Intervo: it's yours to add.
