# Testing Guide

Intervo has four kinds of automated checks. None of them needs an LLM, an API key or a network call to a job site: the suite forces the mock LLM, disables speech recognition and job fetching, and uses fakes for those paths. All run in Docker.

| Kind | Tool | Where | Count (Platform v2) | What it proves |
|---|---|---|---|---|
| Backend unit + integration | pytest | [`backend/tests/`](../backend/tests/) | 295 | Business rules, API behaviour, database constraints, migrations, security properties |
| Frontend component | Vitest + Testing Library | `frontend/src/**/__tests__/` | 33 | Forms, the interview screen, report and progress rendering, i18n (English/Arabic, RTL), the API client, brand assets, accessibility attributes |
| End-to-end | Playwright (Chromium) | [`e2e/tests/`](../e2e/tests/) | 2 | A real browser can complete the whole journey against the real stack |
| ML evaluation | `python -m ml.train` | [`backend/ml/`](../backend/ml/) | n/a | The model beats its baselines on held-out data ([ML_METHODOLOGY](ML_METHODOLOGY.md)) |

Plus static checks: **ruff** (lint and formatting) and **mypy** (types) for Python; **tsc** (types, via `npm run typecheck`) and **ESLint** for TypeScript.

**Platform v2 (2026-11-23):** backend 295 passed; ruff, ruff format and mypy clean; frontend 33 passed with ESLint, tsc and `next build` clean; e2e 2 passed in about 17 s. On top of that, a scripted **live smoke test** ran the whole API journey with the real local model and speech recognition ([PLATFORM_V2_REPORT §2](PLATFORM_V2_REPORT.md#2-how-it-was-verified)). Release 1 (Phase 8) also ran everything in a **fresh clone** with no cache and empty volumes ([RELEASE_READINESS.md](RELEASE_READINESS.md)).

## 1. Backend tests

```bash
docker compose --profile test run --rm --build backend-test
```

`backend-test` is the backend image plus test tools. It uses a **separate database**, `intervo_test`, created automatically, so your real data is never touched ([`conftest.py`](../backend/tests/conftest.py) refuses to run against the main database). Each test starts from empty tables and an empty upload folder.

With coverage, lint and types:

```bash
docker compose --profile test run --rm --build backend-test sh -c "pytest --cov && ruff check . && ruff format --check . && mypy app ml"
```

Measured on 2026-10-16 (release 1): 225 passed, 96% line coverage; v2 adds 70 tests (89% coverage at the v2 checkpoint). The least-covered file, `cv/text_extraction.py` at 55%, is a special case: its parsing code runs in a child process, which coverage can't trace. The hostile-file tests exercise it end to end anyway.

| File | What it covers |
|---|---|
| `test_auth.py` | registration, login, sessions, password change, deletion, rate limits, CSRF |
| `test_profile.py`, `test_cv.py`, `test_jobs.py` | profile, CV upload/parsing/review, job analysis, CV comparison |
| `test_questions.py` | bank validity, rubric matching, selection for **every** role × type × level, follow-ups |
| `test_interviews.py` | state machine, idempotent answers, resume, inactivity, privacy |
| `test_ml.py` | features, leakage safety, dataset parsing, model loading, fallback |
| `test_evaluation.py` | the four layers, text-only LLM outputs, prompt-injection safety, reports |
| `test_progress.py` | progress trends and comparability rules |
| `test_hardening.py` | hostile uploads (zip bomb, encrypted PDF, fake file types…), expired sessions, no error leakage, log privacy, an authorisation sweep |
| `test_health_and_migrations.py` | health checks, error format, **models match migrations**, downgrade→upgrade |
| `test_llm_v2.py` | Ollama client (schema-constrained JSON, errors, status), task fallbacks, prompt-injection fencing, quote verification |
| `test_career_profile.py` | career preferences, completeness, AI CV extraction in the background, Arabic CV headings |
| `test_interview_v2.py` | conversation engine, voice/text modes, languages and curated Arabic questions, AI follow-ups, time-boxed and early finish |
| `test_speech_and_eval_v2.py` | transcription with a fake engine and a **real WAV through the sandboxed decoder**, audio metrics, the AI rubric layer, background reports |
| `test_jobs_v2.py` | every provider's normaliser against recorded feeds, SSRF-safe board ids, de-duplication, explainable ranking, title matching, application tracking and privacy |
| `test_roadmap_assistant_dashboard.py` | roadmap generation and progress, assistant grounding and allow-listed actions, dashboard aggregation |

### Mock LLM provider in tests

The standard suite forces `LLM_PROVIDER=mock`, `STT_PROVIDER=none` and `JOB_FETCH_ENABLED=false` ([`conftest.py`](../backend/tests/conftest.py)), and runs background jobs inline (`BACKGROUND_INLINE=true`) so results are deterministic. To exercise AI paths, tests install scripted fakes with `set_llm_provider()` / `set_stt()` ([`tests/fakes.py`](../backend/tests/fakes.py)); job providers are tested against recorded responses through `httpx.MockTransport`. There are no network calls.

### Testing against a real database (not SQLite)

Tests run on PostgreSQL, the same as production. That catches problems an in-memory database would hide: JSONB behaviour, constraint names, `SELECT … FOR UPDATE` row locks and migrations.

## 2. Frontend tests

With Node.js 22 installed:

```bash
cd frontend
npm ci
npm test
npm run typecheck
npx eslint
```

Tests replace `fetch` with fakes, so no backend is needed. The timeout is 15 s per test ([`vitest.config.mts`](../frontend/vitest.config.mts)), because UI tests can exceed the 5 s default on a busy machine (this happened in Phase 6).

## 3. End-to-end tests

Start the app, then run the browser tests in Playwright's official image:

```bash
docker compose up -d --wait
docker compose --profile e2e run --rm e2e
```

The `full-journey` test signs up a fresh account, uploads a CV, sets career preferences, picks a job, completes a technical interview, checks the report's layer labels, opens progress, generates a roadmap, opens opportunities, asks the assistant a question, switches the UI to Arabic (checks right-to-left), logs out and back in through the account menu, and finally **deletes the test account** so nothing is left behind. A second test checks the security headers, including `microphone=(self)`. It runs against the stack in mock mode (`LLM_PROVIDER=mock`), so it is deterministic. Measured: **2 passed in about 17 s**.

The e2e container reaches the app at `http://frontend:3000`, over plain HTTP, so it needs `APP_ENV=development` (or `COOKIE_SECURE=false`): browsers drop "Secure" cookies on plain HTTP.

On failure, Playwright saves a screenshot and a trace in `e2e/test-results/`. Open a trace with `npx playwright show-trace <path>/trace.zip`, run from the `e2e` folder.

## 4. ML evaluation

Training is also a test: it **refuses to export** a model that doesn't beat both baselines on held-out data. Run it as described in [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md). Two runs from scratch produced identical metrics.

## 5. Checks that were run manually

| Check | Result |
|---|---|
| Answer submission latency (44 answers, 6 interviews, 32-core host) | median 0.16 s, **p95 0.64 s**, max 0.73 s (target: p95 < 3 s) |
| Report latency | 25–110 ms when answers are already evaluated |
| Data survives `docker compose down && up --force-recreate` | ✅ (Phases 2–4; Phase 8 clean run: login, CV, job, interview and a byte-identical frozen report) |
| Database down → API 503, recovers automatically | ✅ (Phase 2; Phase 8: ready again ~2 s after the database restarts, no backend restart) |
| Backend down → pages still load, API returns 502 `backend_unavailable` | ✅ (Phase 8) |
| Model artifact missing → app stays ready, estimates labelled `heuristic-v1` | ✅ (Phase 8, with `MODEL_VERSION=does-not-exist`) |
| Backup and restore, in place and into new empty volumes | ✅ (Phase 8 drill, see [DEPLOYMENT](DEPLOYMENT.md#backup-and-restore)) |
| Accessibility (axe-core, WCAG 2.2 AA) on all main pages, light and dark | ✅ 0 violations after one fix (Phase 6) |
| Dependency audit (`pip-audit`, `npm audit --omit=dev`) | ✅ (v2, 2026-11-23) after upgrading pypdf 6.21.0 → 6.21.4 (11 advisories); npm 0 vulnerabilities. PyTorch's `+cpu` build can't be audited automatically. |
| Live smoke test with Ollama + faster-whisper (v2) | ✅ voice transcript in 3.8 s, interviewer turns 1.3–2.7 s, 6-answer AI report in ~2 min, assistant (Egyptian Arabic) 5.4 s, all 7 keyless job sources OK |
| Recommendations / dashboard latency (v2, ~3,900 cached listings) | listing load 1.2 s → ~0.2 s after deferring descriptions; ranking ~0.2 s |
| Voice in a real browser with a microphone | ⚠️ not automated: verified through the API with a real recording and by the e2e header check |

## 6. When a test fails

1. Read the **first** failure: later ones are often consequences.
2. Run that test alone: `docker compose --profile test run --rm backend-test pytest tests/test_cv.py -k zip`.
3. The test image contains a copy of the code from when it was built. Rebuild it (`--build`) after changing code, or mount your code instead: `docker compose --profile test run --rm -v ./backend:/app backend-test pytest` (on Git Bash, put `MSYS_NO_PATHCONV=1` first).
4. A failure that only appears under load and mentions a timeout isn't a logic bug: rerun it, and check the machine isn't busy.
5. More help: [TROUBLESHOOTING.md](TROUBLESHOOTING.md) and [Tutorial 09](tutorials/09-debugging-common-issues.md).

## 7. What each kind of test can and can't prove

- **Unit tests** prove a function follows its rules, such as selection scoring or rubric matching. They can't show the rules are *good* rules.
- **Integration tests** prove the pieces work together with a real database. They can't show the UI works.
- **E2E tests** prove a user can actually complete a journey. They're slow, so there are few of them.
- **ML evaluation** proves the model generalises to new *science* questions. It can't prove it works well on real interview answers ([ML_METHODOLOGY §6](ML_METHODOLOGY.md#6-limitations-and-potential-bias)).
