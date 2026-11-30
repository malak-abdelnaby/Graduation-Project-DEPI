# Tutorial 04: Following an interview request

## Learning objectives

- Follow one answer from the browser, through the proxy and backend, into the database and back.
- Understand idempotency, row locks, and the session state machine with real code.
- See how a follow-up question is decided.

## Prerequisites

- Intervo running, with an account and at least one target job ([Tutorial 03](03-running-the-application.md)).
- [Tutorial 02](02-understanding-the-codebase.md) read.

## Relevant files

| Step | File |
|---|---|
| Screen and submit | [`frontend/src/components/interview-session.tsx`](../../frontend/src/components/interview-session.tsx) |
| API client | [`frontend/src/lib/api.ts`](../../frontend/src/lib/api.ts) (`submitAnswer`) |
| Proxy | [`frontend/src/app/api/[...path]/route.ts`](../../frontend/src/app/api/%5B...path%5D/route.ts) |
| Endpoint | [`backend/app/interviews/router.py`](../../backend/app/interviews/router.py) (`submit_answer`) |
| Logic | [`backend/app/interviews/service.py`](../../backend/app/interviews/service.py) (`submit_answer`) |
| State rules | [`backend/app/interviews/state.py`](../../backend/app/interviews/state.py) |
| Follow-up rule | [`backend/app/questions/follow_up.py`](../../backend/app/questions/follow_up.py) and [`evaluation/rubric.py`](../../backend/app/evaluation/rubric.py) |

## The journey of one answer

```mermaid
sequenceDiagram
    participant U as You (browser)
    participant F as Next.js proxy
    participant R as FastAPI router
    participant S as interviews/service.py
    participant DB as PostgreSQL
    U->>F: POST /api/interviews/{id}/answers<br/>cookie + X-Requested-With + Idempotency-Key
    F->>R: same request, over the Docker network
    R->>R: auth (cookie → user), CSRF check, key format, rate limit
    R->>S: submit_answer(user, id, body, key)
    S->>DB: SELECT session … FOR UPDATE (row lock)
    S->>S: retry? right question? session in progress?
    S->>DB: INSERT answer
    S->>S: rubric keyword coverage < 50%? → add a follow-up question
    S->>S: no unanswered question left? → state: completed
    S->>DB: COMMIT
    R-->>U: 201 + updated interview (next question)
```

## Steps

### 1. Start an interview and watch the network

1. Open your browser's developer tools (F12) and select the **Network** tab.
2. In Intervo go to **Interviews → New interview**, pick a job, choose **Technical** with 3 questions, and click **Start interview**.
3. You'll see `POST /api/interviews` (creates a **draft**) and then `POST /api/interviews/{id}/start` (selects questions and moves the session to **in progress**).

Click the `start` request and look at the response: `current_question.selection_reason` explains *why* that question was chosen. The rules behind it are at the top of [`questions/selection.py`](../../backend/app/questions/selection.py).

### 2. Submit a deliberately short answer

Type `I'm not sure.` and submit. In the Network tab, open the `answers` request:

- **Request headers:** `Idempotency-Key: 3f2c…` and `X-Requested-With: intervo`.
- **Response:** `201`, and `current_question.kind` is `"follow_up"`.

Why a follow-up? `plan_follow_up` ran `rubric_coverage` on your answer. It found none of the question's key points, which is below the 50% threshold, so it added one follow-up about the first missing point. A follow-up never gets its own follow-up.

### 3. See the safe retry

Simulate a lost response: in the Console tab, run this (replace the two IDs with the values from the previous response):

```js
const send = () => fetch("/api/interviews/INTERVIEW_ID/answers", {
  method: "POST",
  headers: { "Content-Type": "application/json", "X-Requested-With": "intervo", "Idempotency-Key": "tutorial-key-1" },
  body: JSON.stringify({ question_id: "CURRENT_QUESTION_ID", text: "A retried answer" }),
}).then(r => r.status);
await send();  // 201: saved
await send();  // 200: recognised as a retry, nothing duplicated
```

Now change the key to `tutorial-key-2` and send again: `409 already_answered`.

In [`service.py`](../../backend/app/interviews/service.py), find the lines that make these three decisions. They're near the top of `submit_answer`.

### 4. Look at the database

```bash
docker compose exec db psql -U intervo -d intervo -c "SELECT position, kind, source, left(text, 50) AS question FROM session_questions ORDER BY session_id, position;"
```

Main questions sit at positions 10, 20, 30. Your follow-up sits at 15, right after its parent. Spacing positions by 10 means a follow-up can be inserted without renumbering anything.

```bash
docker compose exec db psql -U intervo -d intervo -c "SELECT left(text, 40) AS answer, idempotency_key, evaluation_status FROM answers;"
```

`evaluation_status` is `completed`: each answer is evaluated right after it's saved (the answer is committed first, so a failed evaluation never loses it). The four evaluation layers are in the `evaluations` table; [SCORING_AND_FEEDBACK.md](../SCORING_AND_FEEDBACK.md) explains each one. If you ever see `failed`, the report step evaluates that answer again.

### 5. Refresh mid-interview

Type something into the answer box, **don't submit**, and reload the page. Your text is still there: it's saved in the browser's `localStorage` under `intervo:draft:<question id>`. The question itself comes back from `GET /api/interviews/{id}`, which always returns the first unanswered question.

### 6. Break a rule on purpose

Try `POST /api/interviews/{id}/start` on the running interview (from the Console, like step 3). You get `409 invalid_state_transition`, because `in_progress → in_progress` isn't in the `ALLOWED` table in [`state.py`](../../backend/app/interviews/state.py).

## Expected behaviour

| Action | Result |
|---|---|
| Short answer to a main question | `201`, a follow-up appears |
| Same Idempotency-Key twice | `201`, then `200` |
| Different key, same question | `409 already_answered` |
| Start an in-progress interview | `409 invalid_state_transition` |
| Last question answered | `status: "completed"`, reference answers revealed |

## Troubleshooting

- **`403 csrf_header_missing` in the console:** you left out `X-Requested-With: intervo`.
- **`409 not_current_question`:** you used an older question's ID. Use `current_question.id` from the latest response.
- **`404`:** the interview ID is wrong, or belongs to another account.

## Exercise

The follow-up threshold is `COVERAGE_THRESHOLD = 0.5` in [`follow_up.py`](../../backend/app/questions/follow_up.py). What would change for users at `0.25`? At `1.0`? Which test in [`test_questions.py`](../../backend/tests/test_questions.py) would fail if you changed it, and why?

## Verify completion

You can explain, with file names, why pressing Submit twice on a slow connection never stores two answers.
