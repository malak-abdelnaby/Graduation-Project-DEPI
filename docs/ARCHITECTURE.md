# Intervo Architecture

> **Status (Platform v2, audited against the code on 2026-11-23):** everything here describes **code that exists and runs**.
> v2 added a local LLM (Ollama, optional), voice interviews, Arabic and Egyptian Arabic, job recommendations from public job APIs, roadmaps, a career companion and a unified dashboard. Assessment of the starting point: [PLATFORM_V2_ASSESSMENT.md](PLATFORM_V2_ASSESSMENT.md).
> More diagrams (data flow, interview sequence, ML training, Docker networking): [SYSTEM_DIAGRAM.md](SYSTEM_DIAGRAM.md).

## 1. The big picture

Intervo is a **modular monolith** ([ADR-0001](decisions/0001-modular-monolith.md)): one backend application split into internal modules, plus a separate frontend and a separate database. Each runs in its own Docker container.

```mermaid
flowchart LR
    U[Browser] -->|HTTP :3000<br/>HTTPS via reverse proxy in production| F[frontend<br/>Next.js]
    F -->|/api/* proxied<br/>http://backend:8000| B[backend<br/>FastAPI]
    B -->|SQL :5432| D[(db<br/>PostgreSQL)]
    B --- V1[[volume: uploads]]
    D --- V2[[volume: pgdata]]
    B -. loads once at start-up .-> M[ML artifact, multilingual<br/>embeddings, Whisper small]
    B -. optional, local .-> O[Ollama<br/>qwen3.5:4b on the host]
    B -. HTTPS, keywords only .-> J[public job APIs<br/>Arbeitnow, Himalayas, Greenhouse…]
```

**Why it's shaped this way:**

- The **browser only ever talks to Next.js.** Next.js forwards `/api/*` to FastAPI over Docker's internal network. Login cookies stay on one origin, and the backend port doesn't need exposing to the internet.
- **FastAPI does all the thinking:** auth, CV parsing, NLP, ML, speech recognition, evaluation, reports, ranking and the assistant. Python is where the data-science libraries are. Every external call (Ollama, job APIs) happens here, so the browser never holds a key.
- **AI is optional and local.** Without Ollama every feature still works through rule-based fallbacks ([LLM_INTEGRATION_GUIDE](LLM_INTEGRATION_GUIDE.md)).
- **PostgreSQL** stores everything that must survive restarts. Uploaded files sit on a named volume, with only their metadata in the database.

## 2. Technology choices

| Layer | Choice | Why |
|---|---|---|
| Frontend | Next.js (App Router) + React + TypeScript | Industry standard; type safety; built-in proxying |
| Styling | Tailwind CSS 4 with MarkeTrax-inspired OKLCH design tokens (light and dark), IBM Plex Sans / Plex Sans Arabic / Plex Mono and Source Serif 4, and an in-repo UI kit ([`components/ui/`](../frontend/src/components/ui/)) | Consistent tokens, accessible primitives, logical (RTL-safe) spacing |
| Languages | Typed client-side i18n ([`src/i18n/`](../frontend/src/i18n/)): English, Arabic (RTL), Egyptian Arabic for speech and chat | [ADR-0011](decisions/0011-multilingual.md) |
| Charts | Hand-written SVG line chart + HTML bars ([`trend-chart.tsx`](../frontend/src/components/trend-chart.tsx)) | Two simple single-series charts didn't justify a library; full control over keyboard access, tooltips and the table view |
| Backend | FastAPI + Pydantic v2 | Typed request and response validation, automatic OpenAPI docs |
| ORM / migrations | SQLAlchemy 2 + Alembic | Explicit SQL control, versioned schema changes |
| Database | PostgreSQL | Relational integrity, JSONB for flexible extracted data |
| NLP | spaCy (blank English tokenizer + PhraseMatcher) for skill extraction; scikit-learn TF-IDF and sentence-transformers all-MiniLM-L6-v2 for answer features; paraphrase-multilingual-MiniLM-L12-v2 for Arabic answers and job matching (CPU, baked into the image) | Fast, explainable matching against a curated taxonomy; lexical and semantic similarity ([NLP_GUIDE](NLP_GUIDE.md), [ADR-0005](decisions/0005-local-embeddings.md)) |
| Data files | YAML (`skills.yaml`, `roles.yaml`, `bank/*.yaml`) validated by Pydantic | Reviewable by non-programmers; checked at start-up and in tests |
| ML | scikit-learn random forest (selected over logistic regression by grouped CV), pandas and NumPy for the pipeline | Classic, measurable models; standard for teaching ([ML_METHODOLOGY](ML_METHODOLOGY.md)) |
| GenAI | `Task`/`run_task` with schema-validated JSON, fenced untrusted input and rule fallbacks; Ollama with `qwen3.5:4b` (Apache-2.0) when enabled, `MockLLMProvider` otherwise | [ADR-0002](decisions/0002-mock-llm-provider-first.md), [ADR-0009](decisions/0009-local-llm-ollama.md), [LLM_INTEGRATION_GUIDE](LLM_INTEGRATION_GUIDE.md) |
| Speech | faster-whisper `small` (MIT, CPU int8) for speech-to-text, PyAV decoding in a sandboxed child process; browser `speechSynthesis` for the interviewer's voice, Piper optional | [ADR-0010](decisions/0010-speech-stack.md) |
| Jobs | `httpx` clients for public job APIs (no scraping, no LinkedIn), fingerprint de-duplication, explainable weighted ranking | [ADR-0013](decisions/0013-job-recommendations.md) |
| Files | `pypdf`, `python-docx` | Pure-Python text extraction with no code execution |
| Auth | argon2id + DB sessions | [ADR-0004](decisions/0004-auth-email-password-sessions.md) |
| Testing | pytest, Vitest + Testing Library, Playwright | Unit, component and end-to-end tests |

Exact versions are pinned in [`backend/requirements.txt`](../backend/requirements.txt) (plus `requirements-ml.txt` and `requirements-dev.txt`) and [`frontend/package-lock.json`](../frontend/package-lock.json).

## 3. Repository layout

```
intervo/
├── docker-compose.yml          # frontend, backend, db (+ test, ml and e2e profiles)
├── .env.example
├── frontend/                   # Next.js app
│   └── src/
│       ├── app/                # pages: /, login, register, dashboard, settings, cv, jobs, jobs/[id],
│       │                       #        interviews, interviews/new, interviews/[id], interviews/[id]/report,
│       │                       #        progress, opportunities, applications, roadmap, assistant;
│       │                       #        + api/[...path] proxy
│       ├── components/         # screens (dashboard, cv-manager, interview-*, report, opportunities,
│       │                       #   applications, roadmap, assistant, avatar…), app-shell, ui/ kit
│       ├── i18n/               # en.ts (defines the keys), ar.ts (must match), locale + RTL switching
│       ├── brand/              # logo and brand assets
│       └── lib/                # api.ts (typed API client), voice.ts (recording, speech), labels, validation
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app factory, middleware, routers
│   │   ├── core/               # config, JSON logging, middleware (request ID, CSRF), errors, rate limiter
│   │   ├── db/                 # engine, per-request session, base model, model registry
│   │   ├── health/             # /api/health/live and /api/health/ready
│   │   ├── auth/               # users, sessions, argon2 hashing, /api/auth/*
│   │   ├── profiles/           # candidate profile, /api/profile
│   │   ├── cv/                 # upload checks, sandboxed text extraction, rule-based parsing, storage
│   │   ├── jobs/               # job description analysis, predefined roles (data/roles.yaml), CV comparison
│   │   ├── nlp/                # skills taxonomy (data/skills.yaml) + spaCy matcher, text helpers
│   │   ├── questions/          # bank/*.yaml, competencies, selection, CV templates, follow-ups
│   │   ├── interviews/         # sessions, state machine, idempotent answers
│   │   ├── ml/                 # shared features, embeddings, model loading + inference + fallback
│   │   ├── evaluation/         # rubric coverage + 4-layer pipeline, evaluations table
│   │   ├── llm/                # providers (mock, Ollama), tasks + fallbacks, prompt-injection safety
│   │   ├── reports/            # session reports (frozen) + progress aggregates, GET /api/progress
│   │   ├── careers/            # career profile, preferences, completeness, /api/capabilities
│   │   ├── speech/             # speech-to-text (sandboxed decode), audio metrics, TTS
│   │   ├── recommendations/    # job providers, aggregator, ranking, applications
│   │   ├── learning/           # curated free learning resources (data/resources.yaml)
│   │   ├── roadmaps/           # readiness, gaps, milestones
│   │   ├── assistant/          # career companion: context retrieval, replies, allow-listed actions
│   │   └── dashboard/          # one aggregated call for the home page
│   ├── alembic/
│   ├── tests/
│   └── ml/                     # training pipeline: download_data, validate_data, train
│       ├── data/               # .gitignored; downloaded datasets
│       ├── reports/            # data validation + last training run (committed)
│       └── artifacts/answer_correctness/<version>/  # model.joblib, model_card.json, metrics.json
├── e2e/                        # Playwright end-to-end test (full candidate journey)
└── docs/
```

Each backend module has the same internal shape: `router.py` (HTTP) → `service.py` (business logic) → `models.py` (SQLAlchemy tables), plus `schemas.py` (Pydantic). **Imports only go downward.** In the larger modules, routers never query the database themselves; they pass the session to a service. Two tiny modules, `profiles` (one table, no service file) and `health` (one `SELECT 1`), do their few queries in the router.

**Training vs. inference.** `backend/ml/` (`python -m ml.train`) runs **at development time**: it downloads data, trains models and writes artifacts. `backend/app/ml/` runs **at request time**: it only loads a finished artifact and predicts. Both use the same feature code (`backend/app/ml/features.py`, imported by the training scripts), so training and production features can't silently drift apart.

## 4. Data model

Seventeen tables, fully described with an ER diagram in [DATABASE_DESIGN.md](DATABASE_DESIGN.md): `users`, `auth_sessions`, `candidate_profiles`, `cv_documents`, `job_targets`, `interview_sessions`, `session_questions`, `answers`, `evaluations`, `session_reports`, and in v2 `job_listings`, `job_fetch_log`, `job_applications`, `career_roadmaps`, `roadmap_milestones`, `assistant_conversations`, `assistant_messages`. Key design choices:

- An interview stores **snapshots** of the CV data and job analysis it used, and each question stores a copy of its text, rubric and reference answer, so old interviews stay interpretable after the CV, job or question bank change.
- `cv_documents` keeps the parser's output (`extracted`) separate from the user's corrections (`reviewed`).
- `evaluations` stores each scoring layer in its own column, plus `methodology_version`, `model_version` and `llm_provider`. `session_reports` freezes each report once built ([ADR-0008](decisions/0008-scoring-contract.md), [SCORING_AND_FEEDBACK](SCORING_AND_FEEDBACK.md)).

## 4a. How a CV and a job become questions

```mermaid
flowchart LR
    CV[CV file] --> CHK[file_checks.py<br/>size, magic bytes, zip bomb] --> EXT[text_extraction.py<br/>child process, time + memory limits]
    EXT --> PARSE[parser.py<br/>sections, titles, dates]
    PARSE --> SK[nlp/skills.py<br/>spaCy PhraseMatcher]
    SK --> REV[user reviews and corrects]
    JD[Job description<br/>or predefined role] --> JA[jobs/analysis.py<br/>required / preferred, level, competencies]
    JA --> SEL
    REV --> SEL[questions/selection.py<br/>scored, explainable choice]
    BANK[(bank/*.yaml<br/>108 curated questions,<br/>Arabic in i18n/ar.yaml)] --> SEL
    SEL --> SESSION[interview session<br/>with selection reasons]
```

Every step is a readable rule, not a statistical model. The UI labels the results as automatically extracted and lets the user correct them. Question selection scores each bank question (role match, required and preferred skills, CV overlap, penalty for recent repeats) and stores a plain-language reason with each chosen question. Personalised templates add questions about a skill shared by the CV and the job, a CV project, or a required skill the CV doesn't mention.

## 5. Interview session state machine

```mermaid
stateDiagram-v2
    [*] --> draft: create (config saved)
    draft --> in_progress: start (questions selected)
    in_progress --> in_progress: submit answer
    in_progress --> completed: last question answered / time is up / finish early
    in_progress --> abandoned: user ends it / 7 days inactive
    draft --> abandoned: user ends it / 7 days inactive
    completed --> [*]
    abandoned --> [*]
```

Transitions live in one function (`interviews/state.py`). Any other transition returns `409 Conflict`.

## 6. Request lifecycle: one answer

```mermaid
sequenceDiagram
    participant B as Browser
    participant F as Next.js
    participant A as FastAPI /interviews
    participant E as evaluation
    participant DB as PostgreSQL
    B->>F: POST /api/interviews/{id}/answers (cookie, Idempotency-Key)
    F->>A: proxy
    A->>DB: SELECT session FOR UPDATE (row lock), check owner + state
    A->>A: same Idempotency-Key already stored? → return it (200)
    A->>DB: insert answer (unique per question)
    A->>A: rubric keyword coverage < 50%? → insert one follow-up question
    A->>A: nothing left to answer? → state: completed
    A->>DB: commit (the answer is safe from here on)
    A->>A: interviewer turn: short acknowledgement (+ AI follow-up if a gap), 25 s budget
    A-->>B: updated interview with the next question
    A--)E: background job: metrics → NLP → ML → feedback → AI rubric (if enabled)
    E->>DB: insert evaluation, answer.evaluation_status = completed
```

In voice mode the browser first records the answer and sends it to `POST /interviews/{id}/transcribe`; the transcript is shown for correction and then submitted as a normal answer with `input_mode: "voice"`. The report is built in the background once the interview completes; the report endpoint answers `202` with progress until it is ready.

## 6a. Job recommendations

```mermaid
flowchart LR
    P[career profile<br/>target roles, skills, prefs] --> Q[search keywords]
    Q --> PR[providers.py<br/>Arbeitnow, Himalayas, Jobicy, RemoteOK,<br/>Greenhouse, Lever, Ashby; Adzuna/Jooble with keys]
    PR --> AG[aggregator.py<br/>normalise, sanitise HTML,<br/>fingerprint de-dup, embed]
    AG --> DB[(job_listings)]
    DB --> RK[ranking.py<br/>skills, title, meaning, level,<br/>location, experience, interview, recency]
    RK --> UI[opportunities page<br/>score + reasons + gaps]
```

Fetching runs in the background with a cache (`JOB_CACHE_MINUTES`); ranking is per request and fully explainable. A role gate keeps skills alone from making a strong match for a different kind of job.

## 7. Cross-cutting concerns

| Concern | Plan |
|---|---|
| Config | `pydantic-settings` reading environment variables, all documented in `.env.example` |
| Logging | JSON logs with a request ID. Never logs CV text, answers, passwords or tokens |
| Errors | One error shape: `{"error": {"code", "message", "request_id"}}`. No stack traces sent to clients |
| Rate limits | In-process sliding-window limiter. Login: 10 per email + 100 per IP per 5 min; register: 100 per IP; per user per hour: CV upload 20, interviews 30, answers 120, transcriptions 120, speech synthesis 300, job refreshes 6, roadmaps 20, assistant messages 60 |
| Request size | Bodies over 6 MB are cut off with 413 while arriving ([`core/body_limit.py`](../backend/app/core/body_limit.py)) |
| Untrusted files | CV parsing runs in a child process with a 15 s time limit and 768 MB memory cap ([`cv/text_extraction.py`](../backend/app/cv/text_extraction.py)); audio is decoded in a child process with a 20 s limit and a memory cap ([`speech/stt.py`](../backend/app/speech/stt.py)) |
| Browser security | Content-Security-Policy, X-Frame-Options, nosniff, Referrer- and Permissions-Policy on every page ([`next.config.ts`](../frontend/next.config.ts)); see [SECURITY_AND_PRIVACY](SECURITY_AND_PRIVACY.md) |
| Timeouts | All external or slow calls are wrapped: LLM calls (25 s interactive, 90 s background), job APIs (15 s), file parsing and audio decoding (time and size limits). The Next.js proxy waits up to 120 s. |
| Background work | [`core/background.py`](../backend/app/core/background.py): evaluation, report building, CV AI extraction and job fetching run off the request thread (inline in tests) |
| Health | `/api/health/live` (process up), `/api/health/ready` (DB reachable + migrations at head; also reports the ML model status, which doesn't affect readiness) |
| Untrusted input | CVs, job descriptions, listings, answers, transcripts and chat messages are fenced as data for the model and validated on the way out ([SECURITY_AND_PRIVACY §5](SECURITY_AND_PRIVACY.md#5-prompt-injection-and-generated-text)) |

## 8. Docker topology

| Service | Image | Ports | Volumes | Health check |
|---|---|---|---|---|
| `db` | `postgres:17.6-alpine` | none published | `pgdata` | `pg_isready` |
| `backend` | multi-stage Python 3.12, non-root (uid 10001) | none published (internal 8000) | `uploads` | `/api/health/ready` |
| `frontend` | multi-stage Node 22, standalone output, non-root | `${FRONTEND_PORT:-3000}:3000` | none | HTTP `/` |
| `ollama` (profile `ollama`, optional) | `ollama/ollama:0.35.0` | none published | `ollama_models` | none |

The backend reaches a host Ollama through `host.docker.internal` (`extra_hosts: host-gateway`). The backend image bakes in the embedding models and Whisper `small`, so it needs no downloads at run time. Start-up order uses `depends_on: condition: service_healthy`, not sleeps. The backend runs `alembic upgrade head` before starting the server, so migrations are automatic and idempotent.
