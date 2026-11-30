# Implementation Plan

- **Last updated:** 2026-11-22
- **Current work:** [Platform v2](#platform-v2) is complete (2026-11-23); final report: [PLATFORM_V2_REPORT.md](PLATFORM_V2_REPORT.md). Release-1 phases 1–8 below are complete. v2 is committed as `bc1ea98` (not pushed).

Estimates are rough working-session estimates for an AI-assisted build, not calendar promises.

## Status board

| Phase | Name | Status |
|---|---|---|
| 1 | Discovery and feasibility | ✅ Done (accepted 2026-10-16) |
| 2 | Project foundation | ✅ Done (2026-10-16) |
| 3 | Core interview workflow | ✅ Done (2026-10-16) |
| 4 | ML and NLP | ✅ Done (2026-10-16) |
| 5 | Feedback and reporting | ✅ Done (2026-10-16) |
| 6 | Dashboard and UX | ✅ Done (2026-10-16) |
| 7 | Testing and hardening | ✅ Done (2026-10-16) |
| 8 | Deployment and educational release | ✅ Done (2026-10-16) |

**Order change versus the brief:** Phase 4 (ML) depends only on the shared feature module and the datasets, not on the interview UI, so it can be built alongside Phase 3. The question-bank content (ADR-0007) is authored in Phase 3 because both question selection and the ML reference answers depend on it.

---

## Phase 1: Discovery and feasibility ✅

**Delivered:** `DATASET_FEASIBILITY.md`, ADRs 0001–0008, `PRD.md`, `ARCHITECTURE.md` (planned), this plan, `docs/README.md`.

**Exit criteria:**
- [x] Blocking decisions D1–D4 answered by the owner
- [x] Dataset licences verified at the source (SemEval: licence file; Mohler: author page)
- [x] ML task, splits, baselines and acceptance criteria written down before any training
- [x] Owner reviews and accepts the PRD and ADRs

## Phase 2: Project foundation ✅

1. `git init`, `.gitignore`, `.editorconfig`, licence files (app code; dataset attributions).
2. Backend skeleton: app factory, settings, JSON logging + request ID, error handler, health endpoints.
3. DB: SQLAlchemy base, Alembic, first migration (users, auth_sessions, candidate_profiles).
4. Auth module: register, login, logout, me, change password, delete account, with tests.
5. Frontend skeleton: Next.js + TypeScript + Tailwind, API client, `/api` proxy, layout, login and register pages.
6. Docker: two multi-stage Dockerfiles, `docker-compose.yml` with health-checked start-up, `.dockerignore`, `.env.example`.
7. CI-style local scripts: lint (ruff, eslint), type check (mypy, tsc), tests.

**Exit criteria (all met, 2026-10-16):**
- [x] `docker compose up --build -d --wait`: `db`, `backend` and `frontend` all healthy
- [x] Register, log in, log out, profile edit and protected-page redirect work in the browser (desktop and 375 px mobile width)
- [x] Data and login survive `docker compose down && up`
- [x] Backend: 27 tests pass in Docker (`backend-test`); ruff and mypy clean
- [x] Frontend: 11 Vitest tests pass; `tsc`, ESLint and `next build` clean
- [x] Degraded mode: DB down → readiness 503 and API 503 `database_unavailable`; backend down → proxy 502 `backend_unavailable`; recovers automatically
- [x] Backup and restore of the database and uploads volume tested

**Deviations and notes:**
- Step 7 is "lint/type-check/test commands" documented in DOCKER_GUIDE. No CI pipeline yet (no remote repository configured).
- Rate limiting was split into a strict per-email and a loose per-IP limit after finding that `X-Forwarded-For` can be spoofed when Intervo is exposed directly (documented in DEPLOYMENT §5).
- `npm audit` reports advisories in **dev-only** packages (0 in production dependencies). Reviewed again in Phase 7.
- Application code licence: not chosen yet (owner decision).
**Docs:** root `README.md`, `DOCKER_GUIDE.md`, `DEPLOYMENT.md` (first version), `DATABASE_DESIGN.md` (first version), tutorials 01 and 03.

## Phase 3: Core interview workflow ✅

1. CV upload: validation (size, extension, magic bytes, zip-bomb check), text extraction in a time- and memory-limited child process, storage on the volume, editable result.
2. Skills taxonomy (137 skills) + spaCy PhraseMatcher; job description analysis; 6 predefined roles.
3. Question bank YAML + schema validation at start-up and in tests.
4. Question selection + CV-personalised templates + rule-based follow-ups.
5. Interview sessions: state machine, idempotent answer submission with row locking, resume after refresh, 7-day inactivity rule.
6. Frontend: CV, jobs, job detail, interview setup, interview, history and dashboard screens.

**Exit criteria (met, 2026-10-16):**
- [x] Full interview completed in the browser and through the API, persisted, and survives `docker compose down && up`
- [x] Evaluation shown as "not available yet" (`evaluation_status: pending`), clearly labelled
- [x] Backend: 175 tests pass in Docker (108 of them are question-selection combinations); ruff and mypy clean
- [x] Frontend: 15 Vitest tests pass; `tsc`, ESLint and `next build` clean
- [x] Real multipart CV upload through the Next.js proxy, 375 px mobile layout without sideways scrolling, draft answer recovered after reload
- [x] Migration `0001 → 0002` applied to a database that already held Phase 2 data

**Deviations and notes:**
- **Question bank has 98 questions, within the 80–120 target.** Phase 3 shipped with 70; 28 were added afterwards, mostly for product management, general behavioural/situational and frontend, plus intern/junior and senior/lead questions. Every role × interview type × level combination is covered (tested). Adding questions needs no code changes.
- A "mixed" interview with fewer than 5 questions has no room for a personalised CV question (by design: at least 60% technical).
- Follow-ups use rubric *keyword* coverage, a deterministic heuristic that can miss points made in other words. The follow-up text says so.
- Competency detection in job descriptions uses cue words. Example found and fixed while testing: "dashboards for leadership" was read as a leadership requirement.
- Backend image grew from ≈350 MB to ≈770 MB (spaCy and its numeric libraries).

**Docs:** `API_GUIDE.md`; `DATABASE_DESIGN.md` and `ARCHITECTURE.md` updated; tutorials 02, 04 and 07 (07's code was applied and its tests passed before publishing).

## Phase 4: ML and NLP ✅

1. `download_data.py` (SHA-256 pinned, safe manual fallback), `validate_data.py` → [`backend/ml/reports/data_validation.md`](../backend/ml/reports/data_validation.md).
2. Shared [`app/ml/features.py`](../backend/app/ml/features.py): 10 lexical, semantic and length features, with local MiniLM embeddings baked into the image.
3. Baselines (majority, TF-IDF threshold) vs logistic regression and random forest, `GroupKFold` by question.
4. One-time test evaluation on all official test splits, plus Mohler transfer.
5. Artifact `20261016-random_forest` + model card; backend loader with checks, start-up loading, labelled heuristic fallback, `ml_model` in the health endpoint, `MODEL_VERSION` rollback.

**Exit criteria (met, 2026-10-16):**
- [x] Model accepted: macro-F1 **0.528** vs best baseline **0.409** on the combined unseen-questions test
- [x] `python -m ml.train` run twice from scratch → identical `metrics.json`
- [x] Backend loads the model at start-up (health: `loaded`). A missing or invalid model → `fallback`, tested and checked live
- [x] 185 backend tests pass (10 new ML tests); ruff and mypy clean on `app` and `ml`

**Deviations and notes:**
- Training code and artifacts live in `backend/ml/`, not the repo root (ADR-0006 amendment: Docker build context).
- The Mohler server's TLS chain is incomplete. The download script asks for a manual download instead of disabling verification.
- XGBoost was not tried: the forest's +0.02 macro-F1 over logistic regression gave no reason to add model capacity.
- The backend image grew from ≈0.77 GB to ≈2.6 GB (CPU PyTorch + transformers), and backend RAM is ≈740 MB with both models loaded.
- The model is moderate (macro-F1 0.53) and "partial" predictions are weak (precision 0.35). Phase 5 must present the output as an estimate. See ML_METHODOLOGY §6.

**Docs:** `ML_METHODOLOGY.md`, `ML_PIPELINE_GUIDE.md`, `NLP_GUIDE.md`, tutorials 05 and 06, ADR-0006 amendment, dataset report open items closed.

## Phase 5: Feedback and reporting ✅

1. Evaluation pipeline over the four layers ([ADR-0008](decisions/0008-scoring-contract.md)), run right after each answer is stored, with methodology, model and provider versions saved (`evaluations` table, migration `0003`).
2. `LLMProvider` protocol + `call_provider` (timeout, schema validation, one retry) + `MockLLMProvider`, with text-only output schemas.
3. Session report: overview, per-competency key-point coverage (follow-ups counted), strongest areas, recurring gaps, ML label counts, job requirements mentioned or not, generated summary, methodology and limitations. Built on first request and frozen (`session_reports`).
4. Report page with a layer label on every value, per-question layered feedback, and a link from completed interviews.

**Exit criteria (met, 2026-10-16):**
- [x] Every answer evaluated on submit (≈0.4–0.6 s per answer, measured). Older `pending` answers are evaluated when the report is first built (checked on a Phase 3 interview)
- [x] Report frozen after first build (same `created_at` on repeat requests, tested)
- [x] Provider failure keeps the measured layers; invalid or numeric provider output rejected; mock doesn't echo or obey answer text (tested)
- [x] Backend: 198 tests pass; ruff and mypy clean. Frontend: 18 tests pass; `tsc`, ESLint and `next build` clean
- [x] Report page checked in the browser at desktop and 375 px widths (no sideways scrolling)

**Deviations and notes:**
- No `generate_questions` provider method: questions come from the curated bank (ADR-0007), so it isn't needed until a real LLM is chosen.
- Evaluations are shown only after the interview is completed (in the report), not after each answer, so feedback doesn't change how later questions are answered.
- Relevance thresholds (0.5 / 0.3) and the strong/weak cut-offs (60% / 50%) are presentation conventions, not validated thresholds. Documented as such.

**Docs:** `SCORING_AND_FEEDBACK.md`, `LLM_INTEGRATION_GUIDE.md` (with the "no real LLM connected" notice); API guide, database design, architecture and READMEs updated.

## Phase 6: Dashboard and UX (~1–2 sessions)

✅ **Done (2026-10-16).**

- `GET /api/progress` (from frozen reports; comparability rules, `excluded_sessions`) + 4 tests.
- `/progress` page: stat tiles, key-point coverage trend, ML-estimate trend (separate charts, one axis each), competency bars with the latest marker, history. Hand-written SVG chart with keyboard focus, hover/focus tooltips and a table view. Series colour validated with the data-viz palette checker on both themes.
- Accessibility: axe-core scan (WCAG 2.2 AA + best practice) of all main pages in dark mode, and the report, progress and landing pages in light mode. One issue found (invalid definition-list markup on the report) and fixed, now 0 violations. Keyboard tooltips checked with real Tab presses.
- Brand: the owner's `logo.png` is used as an icon in the header, the favicon and Apple touch icon, the full logo on the landing page and in the README (optimised copies in `frontend/public/brand/`, original kept at the repo root).
- Frontend: 21 tests pass (Vitest timeout raised to 15 s after load-related timeouts). Backend: 202 tests pass.

**Deviations:** no demo-seed command. Showing invented history would contradict "no fabricated data", and every chart already works from real interviews. Recharts was not used (see ARCHITECTURE).
**Docs:** `FAQ.md`, tutorial 08, README "Using Intervo", API guide, scoring doc §7.

## Phase 7: Testing and hardening (~1–2 sessions)

✅ **Done (2026-10-16).**

- Coverage measured (pytest-cov): **96%** backend lines. New `test_hardening.py`: 9 hostile uploads (zip bomb, encrypted/oversized/empty PDFs, truncated or fake files), a crashed parser process, expired sessions, cookie flags, no error leakage, failed evaluation retried later, **log privacy**, and an authorisation sweep over every ID-based endpoint. 225 backend tests pass.
- Playwright e2e in Docker (`--profile e2e`): the full journey in Chromium, plus security headers. 2 passed. It found a real bug: after deleting an account the user landed on /login instead of the home page. Fixed with a `signOutTo` helper in the auth context.
- Security review: no string-built SQL; no `.env` in images; non-root containers; `pip-audit` and `npm audit` clean. Hardening added: Content-Security-Policy and Permissions-Policy headers; backend code root-owned and read-only; expired-session clean-up.
- Performance: 44 answers, p95 **0.64 s** (target < 3 s); reports 25–110 ms.
- Troubleshooting entries reproduced where possible (missing password, port conflict, `FRONTEND_PORT` fix, DB/backend outages, model fallback, Git Bash paths, TLS chain).

**Not done / notes:** the timeout path of CV extraction isn't covered by a test (it runs in a child process); the migration test covers base↔head and the 0001→0003 upgrade on real data was checked manually; the CSP still needs `'unsafe-inline'`.
**Docs:** `TESTING_GUIDE.md`, `SECURITY_AND_PRIVACY.md`, `TROUBLESHOOTING.md`, tutorial 09.

## Phase 8: Deployment and educational release (~1 session)

✅ **Done (2026-10-16).** Full results: [RELEASE_READINESS.md](RELEASE_READINESS.md).

- **Clean-environment validation:** fresh `git clone`, new `.env`, `--no-cache --pull` build, empty volumes, separate Compose project. All ten checks from the brief §9.3 pass. The **first** run failed and found two real bugs, both fixed:
  1. `.gitignore`'s bare `data/` rule hid `backend/app/jobs/data/roles.yaml` and `backend/app/nlp/data/skills.yaml`, so they had never been committed and a fresh clone's backend couldn't start. Now `/data/` (root only).
  2. `npm run typecheck` failed in a fresh clone because Next.js's generated route types didn't exist yet. The script now runs `next typegen` first.
- **Backup/restore drill:** the documented commands restored everything in place and into brand-new empty volumes; the frozen report came back byte-identical.
- **Docs audit:** every link and anchor resolves; every endpoint in the docs exists and all 28 are documented; ML numbers match `metrics.json`; stale status notes updated. Drift fixed: ADR-0002, 0007 and 0008 amended to describe what was built; the LLM settings that aren't wired through Compose are now said to be so; ARCHITECTURE's table count, question count and module layout corrected.
- **New docs:** `SYSTEM_DIAGRAM.md`, `GLOSSARY.md`, `LEARNING_PATH.md` (every command and expected output run for real), `CONTRIBUTING.md`, `RELEASE_READINESS.md`.

**Not done / notes:** no second physical machine, Linux host or ARM64 machine was available, so those remain unverified. Performance was measured on a 32-core host, not the 4-core target.
**Owner checkpoint:** real LLM provider or mock? **Owner decision (2026-10-17): keep the mock provider for this release.** ([ADR-0002](decisions/0002-mock-llm-provider-first.md)).
**Docs:** all of the above, plus updates to README, docs/README, DEPLOYMENT, TESTING_GUIDE, TROUBLESHOOTING, FAQ, PRD (§10 release status), API_GUIDE, DATABASE_DESIGN, LLM_INTEGRATION_GUIDE, tutorial 04.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| ML model doesn't beat the baselines on unseen questions | No ML layer in the app | Honest report; labelled fallback; expert-rating data collection after the MVP |
| Domain shift (science answers → interview answers) | Misleading predictions | Shown only for curated technical questions; the Mohler transfer metric is reported; limitation shown in the UI |
| Backend image size (PyTorch) | Slow builds, disk use | CPU-only wheels, multi-stage build, measured and documented |
| Mock feedback feels thin | Weaker user experience | Clearly labelled; real provider at the release checkpoint |
| Question bank quality | Poor practice value | Schema validation at start-up and in tests; question review checklist in `CONTRIBUTING.md` |
| Dataset host goes offline | Training not reproducible | SHA-256 pins; the committed artifact keeps the app working; docs explain manual placement |

---

## Platform v2

Assessment and architecture: [PLATFORM_V2_ASSESSMENT.md](PLATFORM_V2_ASSESSMENT.md). Decisions: ADRs [0009](decisions/0009-local-llm-ollama.md)–[0013](decisions/0013-job-recommendations.md).
Each task goes through inspect → plan → implement → test → review → document. A task is only ticked when it is implemented **and** tested.

### Status board

| Phase | Name | Status |
|---|---|---|
| V1 | Audit (Intervo + MarkeTrax design language) | ✅ Done (2026-11-22) |
| V2 | Architecture + design system | ✅ Done (2026-11-22) |
| V3 | Career profile + CV analysis | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V4 | Multilingual foundation | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V5 | Live voice interview | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V6 | Advanced evaluation | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V7 | Job recommendations + application tracking | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V8 | Career roadmap | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V9 | Career companion | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V10 | Avatar | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V11 | Unified dashboard | ✅ Done: unit/integration tested (2026-11-22), e2e + live smoke verified (2026-11-23) |
| V12 | Optimisation + security review | ✅ Done (2026-11-23): dependency audit (pypdf 6.21.4), sandboxed audio decoding fixed, assessor fairness fix, listing load 1.2 s → ~0.2 s, encoder warm-up |
| V13 | End-to-end validation + docs | ✅ Done (2026-11-23): Docker rebuild, e2e journey, live smoke test with Ollama + Whisper, docs (API, DB, architecture, LLM, security, testing, troubleshooting, README, LICENSING, final report) |

### Decisions log

| Date | Decision |
|---|---|
| 2026-11-22 | Local LLM through Ollama (`qwen3.5:4b`, Apache-2.0) beside the mock; every AI task keeps a labelled rule fallback (ADR-0009) |
| 2026-11-22 | faster-whisper `small` for STT; TTS = browser voices by default, Piper as an optional external process (ADR-0010) |
| 2026-11-22 | Client-side typed i18n (en/ar) with RTL; no `[lang]` route restructuring (ADR-0011) |
| 2026-11-22 | AI rubric assessment as a fifth labelled layer with verified evidence quotes (ADR-0012) |
| 2026-11-22 | Job providers: Arbeitnow, Himalayas, Jobicy, RemoteOK, Greenhouse, Lever, Ashby on; Adzuna/Jooble with keys; Remotive opt-in; no LinkedIn (ADR-0013) |
| 2026-11-22 | No pgvector (no DB image change): in-process vectors over the cached listing pool |
| 2026-11-22 | Top navigation bar as in MarkeTrax (both reference apps use a top bar, not a sidebar) |

### Blockers

None. Things that need the owner (not blocking): the code licence, a native-speaker review of the Arabic question translations, Adzuna/Jooble keys if wanted, and hosting/CI ([PLATFORM_V2_REPORT §6](PLATFORM_V2_REPORT.md#6-decisions-for-the-owner)).

### Known technical debt

- Stray empty directory `backend;C` at the repository root (left untouched).
- Ranking scores the whole cached pool per request (~0.35 s at ~3,900 listings); add a per-user cache or pgvector beyond ~20,000 listings.
- In-process rate limits and background jobs assume one backend instance.

### Checkpoint 2026-11-23: validation complete

Verified: backend 295 tests (ruff, mypy clean); frontend 33 tests, ESLint, tsc, `next build`; e2e journey in mock mode; live smoke test with Ollama `qwen3.5:4b` and faster-whisper (details in [PLATFORM_V2_REPORT](PLATFORM_V2_REPORT.md)). Fixed during validation: voice decoding in the sandbox, removed the unimplemented `AUDIO_RETENTION_HOURS`, job relevance (role gate, generic-title matching), assessor dialect fairness and quote fidelity, pypdf advisories, listing-load latency, encoder warm-up.

### Checkpoint 2026-11-22 (session stopped at usage limit)

Done and verified: backend 291 tests pass (ruff, mypy clean, 89% coverage); frontend 26 Vitest tests, ESLint and tsc clean.
Not done: `next build`; rebuilding/running the Docker stack (runtime image needs rebuild for new deps/models; compose needs LLM_PROVIDER/OLLAMA_BASE_URL wiring + `extra_hosts`); updating `e2e/tests/full-journey.spec.ts`; Arabic question-bank translations (`app/questions/i18n/ar.yaml`); docs (API_GUIDE, DATABASE_DESIGN, LLM_INTEGRATION_GUIDE, SECURITY_AND_PRIVACY, TESTING_GUIDE, new LICENSING.md, .env.example); manual voice test in a browser.
