# Tutorial 02: Understanding the codebase

## Learning objectives

- Know where each kind of code lives, and why.
- Recognise the pattern every backend module follows.
- Find your way from a screen in the browser to the code behind it.

## Prerequisites

[Tutorial 01](01-first-time-setup.md) done. Basic Python or TypeScript reading skills.

## The map

```
intervo/
├── docker-compose.yml      ← starts db, backend, frontend together
├── .env.example            ← every setting, documented
├── backend/                ← Python: FastAPI API, NLP, question selection
│   ├── app/
│   │   ├── main.py         ← creates the app, adds middleware, includes every router
│   │   ├── core/           ← cross-cutting: config, logging, errors, CSRF, rate limits, body size
│   │   ├── db/             ← database connection and base model
│   │   ├── auth/           ← accounts and login sessions
│   │   ├── profiles/       ← candidate profile
│   │   ├── cv/             ← CV upload, safe text extraction, parsing
│   │   ├── jobs/           ← job description analysis, predefined roles (data/roles.yaml)
│   │   ├── nlp/            ← skills taxonomy (data/skills.yaml) + spaCy matcher, text helpers
│   │   ├── questions/      ← question bank (bank/*.yaml), selection, templates, follow-ups
│   │   ├── interviews/     ← sessions, state machine, answers
│   │   ├── evaluation/     ← rubric keyword coverage (more in Phase 5)
│   │   └── health/         ← /api/health/live and /ready
│   ├── alembic/versions/   ← database migrations, in order
│   └── tests/              ← pytest tests, one file per area
├── frontend/               ← TypeScript: Next.js web app
│   └── src/
│       ├── app/            ← one folder per URL (cv/, jobs/[id]/, interviews/[id]/, …)
│       ├── components/     ← the actual screens and reusable UI (ui.tsx)
│       └── lib/            ← api.ts (all backend calls), validation.ts, labels.ts
└── docs/                   ← you are here
```

## The backend module pattern

Open [`backend/app/jobs/`](../../backend/app/jobs/). Every feature module has the same files:

| File | Job | Rule |
|---|---|---|
| `models.py` | Database tables (SQLAlchemy classes) | No business logic |
| `schemas.py` | Request/response shapes (Pydantic) | Describes data, doesn't fetch it |
| `service.py` | Business rules: create, read, check permissions | No HTTP details (no `Request`, no status codes except via `AppError`) |
| `router.py` | HTTP endpoints | Thin: parse input, call the service, return output |

Imports only go **downward**: router → service → models. That keeps each layer testable on its own. For example, [`tests/test_questions.py`](../../backend/tests/test_questions.py) tests question selection without any database or HTTP.

Some modules hold **pure logic** with no tables at all: `nlp/`, `questions/selection.py`, `evaluation/rubric.py`, `jobs/analysis.py`. These are the easiest place to start reading, because the same input always gives the same output.

## Data files that drive behaviour

Several important "rules" are data, not code, so non-programmers can review and extend them:

| File | What it controls |
|---|---|
| [`nlp/data/skills.yaml`](../../backend/app/nlp/data/skills.yaml) | Which skills Intervo can recognise, and their spellings |
| [`jobs/data/roles.yaml`](../../backend/app/jobs/data/roles.yaml) | Predefined roles and their skills |
| [`questions/bank/*.yaml`](../../backend/app/questions/bank/) | Every interview question, reference answer and rubric |

All three are validated when the backend starts and by tests. A typo (an unknown skill, a missing reference answer) stops the app with a clear message instead of causing a strange bug later.

## Frontend pattern

- `src/app/<route>/page.tsx` is a small **server** file: page title, auth guard, and sometimes a `<Suspense>` boundary.
- The interactive screen is a **client component** in `src/components/`, for example [`interview-session.tsx`](../../frontend/src/components/interview-session.tsx).
- Components never call `fetch` directly. They call `api.something()` from [`lib/api.ts`](../../frontend/src/lib/api.ts).

Why `<Suspense>` on `/jobs/[id]` and `/interviews/[id]`? Next.js 16 with Cache Components prerenders as much of each page as it can. The ID in the URL is only known when a request arrives, so the part that reads it is wrapped in `<Suspense>` with a loading fallback.

## Steps: trace one screen to its code

1. Open http://localhost:3000/jobs, pick a job, and look at "Skills: job vs. your CV".
2. The URL `/jobs/<id>` maps to [`frontend/src/app/jobs/[id]/page.tsx`](../../frontend/src/app/jobs/%5Bid%5D/page.tsx), which renders `JobDetailView` from [`components/jobs.tsx`](../../frontend/src/components/jobs.tsx).
3. `JobDetailView` calls `api.getJob(id)`, which requests `GET /api/jobs/{id}`.
4. That's `get_job` in [`backend/app/jobs/router.py`](../../backend/app/jobs/router.py), which calls `service.job_detail`.
5. `job_detail` loads your reviewed CV and calls `compare_with_cv` in [`jobs/service.py`](../../backend/app/jobs/service.py). That function decides "Found in your CV" for each skill.

## Exercise

Find where the 7-day inactivity rule for interviews lives. Hint: search the backend for `INACTIVITY_LIMIT`. Which function applies it, and which two endpoints call that function?

## Verify completion

Without searching, you can name the file that answers each of these: "Which skills exist?", "Which questions exist?", "Who may see this job?", "Where is the browser's fetch call made?"
