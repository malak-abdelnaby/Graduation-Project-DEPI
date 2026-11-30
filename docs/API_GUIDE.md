# API Guide

This guide explains Intervo's HTTP API: what each endpoint does, what it expects, and what it returns. Everything here matches the code as of **Platform v2** (API version `2.0.0`): all 56 endpoints in the live OpenAPI document are covered, and no endpoint is described that doesn't exist. Section 4a covers the endpoints added in v2 (career profile, speech, job recommendations, applications, roadmap, assistant, dashboard).

> **The source of truth is the live OpenAPI document**, generated from the code: open **http://localhost:3000/api/docs** while Intervo is running. If this guide and `/api/docs` ever disagree, `/api/docs` is right, and this guide needs fixing.

## 1. REST in 60 seconds

Intervo's API is **REST-style**:

- **Resources** have URLs: `/api/jobs` is the collection of your jobs, and `/api/jobs/{id}` is one job.
- **HTTP methods** say what to do: `GET` reads, `POST` creates or triggers an action, `PUT` replaces, `DELETE` removes.
- **Status codes** say what happened: `2xx` success, `4xx` your request has a problem, `5xx` the server has a problem.
- Bodies are **JSON**, except file uploads (`multipart/form-data`).

## 2. How requests reach the backend

```
Browser ──/api/...──> Next.js proxy (frontend/src/app/api/[...path]/route.ts) ──> FastAPI (backend:8000)
```

The browser only calls `http://localhost:3000/api/...`. The Next.js server forwards each request to FastAPI over Docker's internal network ([ARCHITECTURE.md](ARCHITECTURE.md)). FastAPI's routes all start with `/api`, so paths are identical on both sides.

In the frontend, **every** call goes through [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts): `apiFetch()` adds the required headers and turns errors into an `ApiError`, and the `api` object has one typed function per endpoint.

## 3. Rules that apply to every request

| Rule | Details |
|---|---|
| **Login cookie** | Protected endpoints need the `intervo_session` cookie, which register/login set. It's `HttpOnly`, so JavaScript can't read it, and browsers send it automatically. |
| **CSRF header** | Every `POST`, `PUT`, `PATCH` and `DELETE` must include `X-Requested-With: intervo`, or it's rejected with `403 csrf_header_missing` ([ADR-0004](decisions/0004-auth-email-password-sessions.md)). |
| **Request size** | Bodies over 6 MB are rejected with `413 request_too_large` while they're still arriving ([`core/body_limit.py`](../backend/app/core/body_limit.py)). |
| **Request ID** | Every response has an `X-Request-ID` header. Errors include it too. Search the backend logs for it. |
| **Ownership** | You can only see your own data. Someone else's resource returns `404`, exactly like a resource that doesn't exist, so IDs can't be probed. |

### The error format

Every error, from any endpoint, has the same shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Some fields are invalid.",
    "request_id": "54233371b5d247f4b9279ca115b75801",
    "details": [{ "field": "email", "issue": "value is not a valid email address" }]
  }
}
```

`code` is stable and meant for program logic. `message` is for humans. `details` appears on validation errors (`422`) and lists each invalid field. Submitted values are never echoed back, because they could be passwords.

### Status codes used

| Code | Meaning in Intervo |
|---|---|
| 200 OK | Read or update succeeded, or a safe retry of an answer (see idempotency) |
| 201 Created | Something new was created |
| 202 Accepted | Work continues in the background (job refresh started; report still being built) |
| 204 No Content | Success with nothing to return (logout, delete) |
| 401 Unauthorized | Not logged in, wrong credentials, or session expired |
| 403 Forbidden | CSRF header missing |
| 404 Not Found | Doesn't exist, or isn't yours |
| 409 Conflict | Valid request, but the current state doesn't allow it (e.g. answering a finished interview) |
| 413 Payload Too Large | File over 5 MB or request over 6 MB |
| 415 Unsupported Media Type | Not a PDF or .docx |
| 422 Unprocessable Content | Input failed validation |
| 429 Too Many Requests | Rate limit hit; wait and retry |
| 502 / 504 | The frontend proxy couldn't reach the backend, or it timed out |
| 503 Service Unavailable | Database temporarily unavailable, or an optional engine is off (`stt_unavailable`, `tts_unavailable`) |

## 4. Endpoint reference

### Health (no login)

| Method & path | Purpose |
|---|---|
| `GET /api/health/live` | `{"status":"ok"}` if the process runs |
| `GET /api/health/ready` | `200` with `{"status":"ok","checks":{"database":"ok","migrations":"ok"},"ml_model":{"status":"loaded","version":"…"}}`, or `503` if not ready. `ml_model.status` is `loaded` or `fallback`; it's informational and doesn't affect readiness. |

### Accounts: `/api/auth` ([`auth/router.py`](../backend/app/auth/router.py))

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `POST /register` | `{email, password, display_name}` | `201` user, sets cookie | `409 email_taken`, `422 password_too_short` (min 10), `429` |
| `POST /login` | `{email, password}` | `200` user, sets cookie | `401 invalid_credentials`, `429 too_many_attempts` |
| `POST /logout` | none | `204`, deletes the session | |
| `GET /me` | none | `200 {id, email, display_name}` | `401` |
| `POST /change-password` | `{current_password, new_password}` | `204`, logs out other devices | `401` |
| `DELETE /account` | `{password}` | `204`, deletes all data and files | `401` |

Login limits: 10 attempts per email and 100 per client IP per 5 minutes.

### Profile: `/api/profile`

| Method & path | Body | Success |
|---|---|---|
| `GET /api/profile` | none | `{display_name, target_role, seniority}` |
| `PUT /api/profile` | same shape; `seniority` ∈ `intern, junior, mid, senior, lead` or `null` | updated profile |

### CV: `/api/cv` ([`cv/router.py`](../backend/app/cv/router.py))

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `POST /api/cv` | multipart field `file` (PDF or .docx, ≤ 5 MB) | `201` CV with extraction. Replaces any existing CV. | `413 file_too_large`, `415 unsupported_file_type`, `422 invalid_file`, `422 cv_no_text` (scanned image), `422 cv_unreadable`, `429 too_many_uploads` (20/hour) |
| `GET /api/cv` | none | `200` CV | `404 cv_not_found` |
| `PUT /api/cv/review` | `{skills, job_titles, education, projects, years_experience}` | `200` CV with `reviewed` updated | `422` (e.g. a skill not in the taxonomy) |
| `DELETE /api/cv` | none | `204`, file deleted | `404` |
| `GET /api/skills` | none (public) | `{"skills":[{name, category, category_label}]}` | |

Upload with curl (Bash):

```bash
curl -b cookies.txt -H "X-Requested-With: intervo" -F "file=@my-cv.pdf" http://localhost:3000/api/cv
```

Example response (shortened; real output from Phase 3 testing with the sample CV in [`backend/tests/documents.py`](../backend/tests/documents.py)):

```json
{
  "id": "…",
  "original_filename": "sample-cv.docx",
  "file_type": "docx",
  "size_bytes": 36969,
  "uploaded_at": "2026-10-16T12:26:28Z",
  "extraction_version": "cv-rules-1",
  "extracted": {
    "skills": ["REST APIs", "Python", "FastAPI", "PostgreSQL", "Docker", "CI/CD", "Git", "Django", "Unit Testing", "React", "TypeScript", "SQL", "Redis", "Linux"],
    "job_titles": ["Software Engineer", "Junior Developer"],
    "education": ["BSc Computer Science, University of Somewhere, 2014 - 2018"],
    "projects": ["Budget Tracker"],
    "years_experience": 4.2,
    "years_experience_method": "date_ranges",
    "sections_found": ["summary", "experience", "education", "skills", "projects"],
    "notes": []
  },
  "reviewed": { "skills": ["REST APIs", "…"], "job_titles": ["…"], "education": ["…"], "projects": ["Budget Tracker"], "years_experience": 4.2 }
}
```

`extracted` is what the parser found and never changes. `reviewed` is what the user confirmed, and it's what interviews use.

### Jobs and roles: `/api/jobs`, `/api/roles` ([`jobs/router.py`](../backend/app/jobs/router.py))

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `GET /api/roles` | none | list of predefined roles | |
| `GET /api/jobs` | none | your jobs, newest first | |
| `POST /api/jobs` | `{role_key}` **or** `{title?, description}` (description 100–20,000 chars) | `201` job with analysis and CV comparison | `422` both/neither given, too short, `unknown_role`; `409 too_many_jobs` (50) |
| `GET /api/jobs/{id}` | none | job, analysis, comparison | `404` |
| `DELETE /api/jobs/{id}` | none | `204`. Interviews for it are kept. | `404` |

The `comparison` object:

```json
{
  "has_cv": true,
  "required_found": 6,
  "required_total": 8,
  "matches": [
    { "skill": "Python", "importance": "required", "found_in_cv": true },
    { "skill": "Database Design", "importance": "required", "found_in_cv": false }
  ]
}
```

`found_in_cv: false` means "the CV doesn't mention it", **not** "the candidate lacks it". The UI always uses that wording.

### Interviews: `/api/interviews` ([`interviews/router.py`](../backend/app/interviews/router.py))

| Method & path | Body / headers | Success | Notable errors |
|---|---|---|---|
| `POST /api/interviews` | `{job_id, interview_type, num_questions?, duration_minutes?, seniority?, use_cv, mode, language?, difficulty}` | `201` interview in `draft` | `404` job, `422`, `429` (30/hour) |
| `POST /api/interviews/{id}/start` | none | `200`, status `in_progress`, first question | `409 invalid_state_transition` |
| `GET /api/interviews/{id}` | none | current state (used to resume after a refresh) | `404` |
| `POST /api/interviews/{id}/answers` | `{question_id, text, input_mode}` + header `Idempotency-Key` | `201` new state, or `200` for a retry | `409 already_answered`, `409 not_current_question`, `409 interview_not_active`, `422`, `429` (120/hour) |
| `POST /api/interviews/{id}/transcribe` | multipart: `question_id`, `audio` (at most 12 MB) | `200 {text, language, language_probability, duration_seconds, model, audio_metrics}`. The audio is discarded; the metrics are kept for the answer that follows. | `422 audio_unreadable`, `422 audio_too_short`, `413 audio_too_long`, `503 stt_unavailable`, `429` (120/hour) |
| `POST /api/interviews/{id}/finish` | none | `200`, status `completed` early; answered questions are evaluated and reported | `409` |
| `POST /api/interviews/{id}/abandon` | none | `200`, status `abandoned` | `409` |
| `GET /api/interviews` | none | summaries, newest first (max 100) | |
| `GET /api/interviews/{id}/report` | none | `200` the report (built once in the background, then frozen), or `202 {status, evaluated, total}` while it is still being built: poll again | `409 report_not_available` unless completed, `404` |

`interview_type` is `technical`, `behavioral`, `hr` or `mixed`. `num_questions` is 3–10, or give `duration_minutes` (5–90) instead. `mode` is `text` or `voice`; `language` is `en`, `ar` or `ar-EG` (default: your preferred language); `difficulty` is `easy`, `medium`, `hard` or `adaptive`. Answers are 1–5,000 characters; `input_mode: "voice"` marks text that came from `/transcribe` (and may have been corrected by the user).

**Evaluation:** every answer is evaluated in the background after it's stored, through the four layers in [SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md) plus the optional AI rubric layer ([ADR-0012](decisions/0012-ai-rubric-assessment.md)). `answer.evaluation_status` is `completed`, or `failed` if evaluation broke. The answer is kept either way, and failed answers are evaluated again when the report is built. Evaluation results aren't part of the interview response: they're in the report, once the interview is completed.

#### The report

`GET /api/interviews/{id}/report` returns `{interview_id, created_at, methodology_version, content}`. `content` holds `overview`, `competencies`, `strongest`, `weakest`, `recurring_gaps`, `job_requirements`, `summary` (generated), `questions` (each with its `evaluation`: `metrics`, `nlp`, `ml`, `feedback`) and `methodology` (versions and limitations). Field meanings: [SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md). Example `evaluation.ml` value:

```json
{"label": "incorrect", "probabilities": {"incorrect": 0.98, "partial": 0.02, "correct": 0.0},
 "expected_correctness": 0.01, "method": "ml_prediction", "model_version": "20261016-random_forest"}
```

**Session states** ([`interviews/state.py`](../backend/app/interviews/state.py)): `draft → in_progress → completed`, and `draft/in_progress → abandoned` (manually, or after 7 days without activity).

**What an interview response contains:** while the interview runs, `questions` holds the answered questions plus the current one, and upcoming questions stay hidden. `reference_answer` and `rubric_points` are `null` until the interview is `completed`.

```json
{
  "id": "e7fab8c9-…",
  "status": "in_progress",
  "interview_type": "mixed",
  "job_title": "Software Engineer (Backend)",
  "used_cv": true,
  "bank_version": "bank-9bdc041f978a",
  "progress": { "main_answered": 1, "main_total": 4, "follow_ups": 1 },
  "current_question": {
    "id": "…",
    "number": 2,
    "kind": "follow_up",
    "source": "follow_up",
    "question_type": "technical",
    "text": "Thanks. Let's go one step further: could you also cover how an index speeds up lookups compared with scanning the whole table?",
    "selection_reason": "Follow-up: a keyword check found 0 of 4 key points in your answer, …",
    "answer": null,
    "reference_answer": null,
    "rubric_points": null
  },
  "questions": ["… answered questions, then the current one …"]
}
```

### Progress: `/api/progress`

| Method & path | Success |
|---|---|
| `GET /api/progress` | `{methodology_version, model_version, counts, completed, excluded_sessions, coverage_trend, ml_trend, competencies}` |

Built from the saved reports ([`reports/progress.py`](../backend/app/reports/progress.py)). `coverage_trend` and `competencies` include only reports with the current `methodology_version`. `ml_trend` includes only sessions scored entirely by the currently loaded model. Interviews left out of the charts are counted in `excluded_sessions`. Each trend point is `{interview_id, date, job_title, interview_type, value}` with `value` between 0 and 1.

#### Idempotency: why answers need a key

Networks fail. If the browser sends an answer, the server saves it, and the response gets lost, the user presses Submit again. Without protection, that would save the answer twice.

The client generates a random **Idempotency-Key** for each question and sends the *same* key on every retry ([`interview-session.tsx`](../frontend/src/components/interview-session.tsx)). The server then decides:

- **No answer yet:** save it → `201`.
- **Already answered with this key:** it's a retry → `200` with the current state, nothing duplicated.
- **Already answered with a different key:** `409 already_answered`.

The database enforces one answer per question with a unique constraint, and a row lock on the interview makes simultaneous submissions take turns ([`interviews/service.py`](../backend/app/interviews/service.py)).

## 4a. Platform v2 endpoints

All of these need the login cookie, and state-changing calls need the CSRF header. Rate limits are per user.

### Career profile: `/api/career`, `/api/capabilities` ([`careers/router.py`](../backend/app/careers/router.py))

| Method & path | Body | Success |
|---|---|---|
| `GET /api/career/profile` | none | the career profile the rest of the platform reads: preferences, preferred language, CV summary and a `completeness` score with the items still missing |
| `PUT /api/career/preferences` | `{target_roles (≤5), target_role_key?, locations (≤10), remote_preference?, employment_types, industries, interests, salary_min?, salary_currency? (ISO 4217)}` | updated profile |
| `PUT /api/career/language` | `{language}`: `en`, `ar` or `ar-EG` | `204` |
| `GET /api/capabilities` | none | which optional engines are on (LLM provider and model, speech-to-text, text-to-speech, job fetching). The UI hides or explains features based on this, instead of showing controls that can't work. |

### Speech: `/api/speech` ([`speech/router.py`](../backend/app/speech/router.py), [ADR-0010](decisions/0010-speech-stack.md))

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `GET /api/speech/capabilities` | none | speech-to-text and text-to-speech availability, model and languages, and `audio_stored: false` | |
| `POST /api/speech/transcribe` | multipart `audio` (webm/ogg/wav/mp4/mp3, at most 12 MB), `language?` | `{text, language, language_probability, duration_seconds, model, audio_metrics}` | `413`, `422 audio_unreadable`, `503 stt_unavailable`, `429` (120/hour) |
| `POST /api/speech/synthesize` | `{text (≤1500), language}` | `audio/wav` from Piper, if a voice is installed | `503 tts_unavailable` (the UI falls back to the browser's own voice), `429` (300/hour) |

Audio is decoded in memory, in a sandboxed child process with a memory cap and a time limit, and is never written to disk or stored.

### Job recommendations: `/api/recommendations` ([`recommendations/router.py`](../backend/app/recommendations/router.py), [ADR-0013](decisions/0013-job-recommendations.md))

| Method & path | Query / body | Success | Notable errors |
|---|---|---|---|
| `GET /api/recommendations` | `page`, `page_size` (5–100), `sort` (`match` or `date`), `min_score` (default 40), `remote`, `location`, `employment_type`, `seniority`, `posted_within_days`, `company`, `skill`, `min_salary`, `provider`, `q` | a page of ranked listings; each has a `match` with `score`, `band`, `components`, `matching_skills`, `missing_skills`, `concerns`, `cv_suggestions` and `interview_prep` | |
| `POST /api/recommendations/refresh` | none | `202 {started}`: fetches from the enabled sources in the background | `429 too_many_refreshes` (6/hour) |
| `GET /api/recommendations/providers` | none | each source: enabled or not, whether it needs a key, last fetch, listing count, last error | |
| `GET /api/recommendations/{listing_id}` | none | one listing with its full description (sanitised to plain text) and its match | `404` |

Every listing links to the original posting on the provider's site; Intervo never applies on your behalf and never scrapes LinkedIn. Scores are rounded to 5 points and always come with the reasons behind them. Listings with no real signal (no title, skill or meaning overlap) are hidden unless `min_score=0`.

### Applications: `/api/applications`

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `GET /api/applications?status=` | none | your tracked applications with counts per status | |
| `POST /api/applications` | a listing reference or a manual opening (title, company, URL), optional `status` and `notes` (≤ 5,000 chars) | `201`; tracking the same opening again updates it | `422` |
| `PATCH /api/applications/{id}` | `{status?, notes?}`; status ∈ `recommended, saved, applied, interviewing, rejected, offer, archived` | updated application | `404` |
| `DELETE /api/applications/{id}` | none | `204` | `404` |
| `POST /api/applications/{id}/prepare` | none | `{job_id}`: a practice target made from the opening, ready for a tailored mock interview | `404` |

### Roadmap: `/api/roadmap` ([`roadmaps/router.py`](../backend/app/roadmaps/router.py))

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `GET /api/roadmap` | none | your active roadmap: target role, readiness, skill gaps, milestones (each with a kind, status and resources) and `generated_by` | `404` |
| `POST /api/roadmap` | `{target_role?, role_key?}` | a new roadmap from your profile, interview reports and the target role | `429 too_many_roadmaps` (20/hour) |
| `POST /api/roadmap/refresh` | none | the roadmap recalculated from your latest evidence, keeping milestone progress | `404` |
| `PATCH /api/roadmap/milestones/{id}` | `{status}`: `todo`, `in_progress`, `done` or `skipped` | the updated roadmap | `404` |

Learning resources come from a curated catalogue of free resources ([`learning/data/resources.yaml`](../backend/app/learning/data/resources.yaml)); the model never invents links.

### Career companion: `/api/assistant` ([`assistant/router.py`](../backend/app/assistant/router.py))

| Method & path | Body | Success | Notable errors |
|---|---|---|---|
| `GET /api/assistant/conversations` | none | your conversations, newest first | |
| `POST /api/assistant/conversations` | `{language?}` | `201` an empty conversation | |
| `GET /api/assistant/conversations/{id}` | none | the conversation with its messages | `404` |
| `DELETE /api/assistant/conversations/{id}` | none | `204` | `404` |
| `POST /api/assistant/conversations/{id}/messages` | `{content (≤2000), page?, language?}` | `{user_message, assistant_message}`; the reply carries `actions` | `429 too_many_messages` (60/hour), `404` |

The assistant can only *suggest* actions from a fixed allow-list (`navigate` to an allowed route, `start_interview`, `open_report`, `open_job`, `generate_roadmap`, `refresh_jobs`). Nothing runs until you click it, and every action is checked against your own data on the server.

### Dashboard: `/api/dashboard`

| Method & path | Success |
|---|---|
| `GET /api/dashboard` | one call for the home page: profile completeness, interview counts and recent sessions, score trends, roadmap readiness, top matches, application counts, and `insights` (each `{code, tone, …}`, translated in the UI) |

## 5. Pydantic schemas

Every request body and response is a Pydantic class in the module's `schemas.py`, for example [`interviews/schemas.py`](../backend/app/interviews/schemas.py). FastAPI uses them to:

1. **validate input**: wrong types, missing fields or out-of-range values become an automatic `422` before your code runs;
2. **shape output**: `response_model=...` makes sure only the declared fields are returned, so a password hash can never leak by accident;
3. **document the API**: `/api/docs` is generated from them.

The frontend mirrors these types by hand in [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts). When you change a schema, update both, along with this guide.

## 6. Trying the API

- **Swagger UI:** http://localhost:3000/api/docs lists every endpoint with its schemas. Its "Try it out" button doesn't send the CSRF header, so state-changing calls get `403` there. That's the protection working.
- **curl** (Bash or Git Bash; on PowerShell use `curl.exe`):

```bash
# log in and keep the cookie in cookies.txt
curl -c cookies.txt -H "X-Requested-With: intervo" -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"your passphrase"}' http://localhost:3000/api/auth/login

# then use it
curl -b cookies.txt http://localhost:3000/api/interviews
```

## 7. Adding an endpoint consistently

Step by step in [Tutorial 07](tutorials/07-adding-a-new-api-endpoint.md). In short:

1. Pydantic request/response models in `schemas.py`.
2. Business logic in `service.py`: no HTTP details, always filter by `user.id`.
3. A thin route in `router.py` with `Depends(get_current_user)`.
4. Errors via `AppError(status, code, message)`.
5. Tests in `backend/tests/`, including a "another user gets 404" test.
6. A typed function in `frontend/src/lib/api.ts`.
7. Update this guide.
