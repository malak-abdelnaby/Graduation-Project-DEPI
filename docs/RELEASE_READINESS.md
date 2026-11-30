# Release Readiness Report

- **Release:** first release candidate (end of Phase 8)
- **Date:** 2026-10-16
- **Verdict:** ✅ **Ready for an initial release as a local, Docker-deployed practice and learning tool on x86-64**, with the limitations and owner decisions listed below. Every result in this report was measured; nothing is estimated unless it says so.

## 1. How it was validated

A "clean environment" here means:

- a **fresh `git clone`** of the repository into an empty folder, not the working folder;
- `.env` created from `.env.example` exactly as the README says, with a new random password;
- `docker compose build --no-cache --pull`, so no cached layer or stale base image was reused;
- a **separate Compose project** (`-p intervo-clean`, port 3100), so it had its own empty volumes and network, and couldn't see the development data.

| Item | Value |
|---|---|
| Host | Windows 11 Home, Docker Desktop 29.4.0, WSL2 VM with 8 GB RAM, x86-64 |
| Commit validated | `e7622bb` plus the two fixes in section 3 (applied to the clone, then to the repository) |
| Not available | a second physical machine, a Linux host, an ARM64 (Apple Silicon) machine |

## 2. The ten checks (brief §9.3)

| # | Check | How | Result |
|---|---|---|---|
| 1 | Clean image builds | `docker compose build --no-cache --pull` | ✅ Both images built in **11 min 19 s**, no errors. Backend 2.6 GB, frontend 424 MB. |
| 2 | Service startup | `docker compose up -d --wait` | ✅ All three services healthy in **39 s**, ordered by health checks (no sleeps). ❌ on the first run: see finding 1. |
| 3 | Database readiness | `pg_isready`; Compose health check | ✅ `accepting connections`; backend only started after `db` was healthy |
| 4 | Database migrations | backend log; `alembic_version`; table count | ✅ `0001 → 0002 → 0003` applied automatically; version `0003`; 10 tables |
| 5 | Backend health | `GET /api/health/live` and `/ready` through the frontend | ✅ both `200`; ready reports database `ok`, migrations `ok`, model `20261016-random_forest` loaded |
| 6 | Frontend access | `GET /`, `/login`, `/register`, `/dashboard` | ✅ all `200`; title "Intervo"; CSP and `X-Frame-Options: DENY` present |
| 7 | End-to-end interview | `docker compose --profile e2e run --rm e2e` (Playwright, Chromium) | ✅ **2 passed** in 24.7 s: sign up, CV upload, job, full interview, report with four layer labels, progress page, log out and in, reopen report, delete account; security headers |
| 8 | Persistence after container recreation | seed a user, CV, job, completed interview and report via the API; `down`; `up --force-recreate`; log in again | ✅ everything present; the frozen report was **byte-identical**; the CV file was still in the volume |
| 9 | Configuration through environment variables | change `FRONTEND_PORT=3101`, `LOG_LEVEL=DEBUG`, `MODEL_VERSION=does-not-exist` in `.env`; `up -d --wait` | ✅ only `backend` and `frontend` were recreated (`db` untouched); app served on 3101 and no longer on 3100; DEBUG lines appeared; the model setting took effect (check 10a). Restoring `.env` restored everything. |
| 10 | Graceful handling of dependency failures | see below | ✅ all four cases |

**Check 10 in detail:**

| Failure | Observed behaviour |
|---|---|
| a. Model artifact missing (`MODEL_VERSION=does-not-exist`) | Backend logs an ERROR, stays **ready** (`ml_model: fallback, heuristic-v1`). A completed interview's report labels every estimate `heuristic_fallback / heuristic-v1`, shown as "Heuristic estimate", never as the model. |
| b. Database stopped | `live` 200, `ready` 503 with `"database": "unavailable"`, API calls return `503 database_unavailable` with a request ID and no internal details. After `start db`, ready again in about 2 s **without restarting the backend**. |
| c. Backend stopped | Pages still load (`/` 200); API calls return `502 backend_unavailable` with a friendly message. Recovers on `start backend`. |
| d. Invalid upload (a text file named `cv.pdf`) | `422 invalid_file` "This file isn't a valid PDF." |
| e. LLM provider failure | **Not exercised live:** the only provider is the mock, which can't fail. Covered by automated tests (`BrokenProvider` in `test_evaluation.py`): the answer and its other layers are saved, and the report says written feedback couldn't be generated. |

### Automated tests in the clean clone

| Suite | Command | Result |
|---|---|---|
| Backend | `docker compose --profile test run --rm backend-test` (with coverage) | ✅ **225 passed** in 121 s, **96%** line coverage |
| Backend static checks | `ruff check .`, `ruff format --check .`, `mypy app ml` | ✅ all clean (100 files formatted; 80 files type-checked, app and training code) |
| Frontend | `npm ci`, `npm run lint`, `npm run typecheck`, `npm test` | ✅ lint clean, **21 passed**; typecheck ❌ on the first run, see finding 2 |
| End-to-end | check 7 | ✅ 2 passed |

## 3. Findings: what the clean run caught

The validation did its job: it found two defects that never showed up in the development folder, because that folder had files a fresh clone doesn't.

| # | Defect | Impact | Fix (verified in the clean clone) |
|---|---|---|---|
| 1 | `.gitignore` had a bare `data/` rule, which matches **every** folder called `data`. `backend/app/jobs/data/roles.yaml` and `backend/app/nlp/data/skills.yaml` had therefore never been committed. | **Blocking.** In a fresh clone the backend crashed at start-up (`FileNotFoundError … roles.yaml`) and restarted forever; `up --wait` failed after 22 s. | Rule changed to `/data/` (root only, like `/uploads/` and `/backups/`); both files are now tracked. A guard command was added to [CONTRIBUTING](CONTRIBUTING.md#6-run-validation) and [TROUBLESHOOTING](TROUBLESHOOTING.md). |
| 2 | `npm run typecheck` was a bare `tsc --noEmit`. Next.js generates the global `LayoutProps`/`PageProps` types into `.next/` during a build, which a fresh clone doesn't have yet. | Contributors' type check failed with `Cannot find name 'LayoutProps'`. The Docker build was unaffected. | Script is now `next typegen && tsc --noEmit` (the approach in Next.js 16's docs). Docs changed to use `npm run typecheck`. |

## 4. Backup and restore drill

Using the commands in [DEPLOYMENT.md](DEPLOYMENT.md#backup-and-restore) exactly as written:

| Scenario | Result |
|---|---|
| **In place:** back up, delete every user (cascading to all their data) and every CV file, restore | ✅ All rows back (5 users, 2 interviews, 10 answers, 10 evaluations, 2 reports) and the CV file, still owned by the app user with `600` permissions. Login works; frozen report byte-identical. |
| **New machine:** back up, `docker compose down -v`, start with empty volumes, restore | ✅ Same result. `--clean --if-exists` replaced the empty schema created at start-up. |

Backup size for this small dataset: 40 KB database dump + 35 KB uploads archive. The `backups/` folder is ignored by git (checked).

## 5. Documentation audit

| Check | Result |
|---|---|
| All 21 required documents from the brief §12.1, the decisions index and the 9 tutorials exist with real content | ✅ (plus this report, `DATASET_FEASIBILITY.md` and 8 ADRs) |
| Every relative link and `#anchor` in README and `docs/` resolves | ✅ automated check; the only unresolved paths are generated folders (`node_modules`, `ml/data`) and a file Tutorial 07 asks you to create |
| Every endpoint mentioned in the docs exists; every real endpoint is documented | ✅ compared with the live OpenAPI document (28 endpoints) |
| ML numbers in the docs match `metrics.json` | ✅ macro-F1 0.528 vs 0.409, Spearman 0.581 vs human 0.601, CV scores |
| Every command and expected output in [LEARNING_PATH](LEARNING_PATH.md) | ✅ run in Phase 8; outputs pasted from the real runs |
| Stale "planned / Phase N" notes | ✅ updated |

**Drift found and fixed:**

- ADR-0002, ADR-0007 and ADR-0008 described details that were built differently (method names, per-value layer tags, per-question version fields, a broken trend line). Each now has a dated **amendment**; the original decisions stand.
- `LLM_INTEGRATION_GUIDE` listed `LLM_PROVIDER` and `LLM_TIMEOUT_SECONDS` as settings without saying that Compose doesn't pass them to the container, so setting them in `.env` does nothing today. Now stated, and added to the "add a provider" steps.
- `ARCHITECTURE` said eight tables (there are ten), 70 questions (98), and described `repository.py` files that don't exist.
- Tutorial 04 said answers stay `pending` until "Phase 5"; they're evaluated immediately.
- `DEPLOYMENT`'s expected health response was missing the `ml_model` field.

## 6. Definition of Done (brief §19)

| Area | Item | Status |
|---|---|---|
| Product | CV upload, job description, personalised questions, full text interview, persistence, structured feedback, report history, dashboard from stored data | ✅ all |
| ML | Defined task, documented data and labels, reproducible pipeline, baselines evaluated, honest metrics, model loaded by the backend, ML visibly separate from heuristics and generated text | ✅ all |
| Deployment | Images build, Compose starts, health checks and migrations work, data survives recreation, configuration externalised | ✅ all |
| Deployment | "The documented workflow works in the supported environment"; limitations explicit | ✅ on Windows 11 x86-64; other platforms listed as unverified |
| Documentation | Required docs useful and accurate; README setup works; learning path; real diagrams; ML reproducible | ✅ |
| Quality | No fabricated tests or metrics; no hardcoded secrets; mock functionality clearly labelled; limitations documented | ✅ |

## 7. Known limitations

1. **No real LLM.** Written feedback comes from templates (`mock-v1`), labelled "Template feedback: no AI model was used". The owner reviewed decision D1 at release and chose to keep the mock for this release (section 9).
2. **The ML model is moderate and off-domain:** macro-F1 0.53 on unseen questions (best baseline 0.41), trained on school-science answers, not interview answers. Its "partial" class is weakest. It's shown as an estimate, for technical questions only ([ML_METHODOLOGY](ML_METHODOLOGY.md#6-limitations-and-potential-bias)).
3. **Keyword and similarity checks** can miss correct answers phrased differently, and reward being on-topic rather than right ([SCORING_AND_FEEDBACK](SCORING_AND_FEEDBACK.md)).
4. **English only;** no OCR for scanned CVs; no password reset by email.
5. **Single backend instance:** rate limits are kept in memory, so they reset on restart and don't work across replicas.
6. **The CSP allows `'unsafe-inline'`** scripts and styles (needed by Next.js without a nonce setup).
7. **No HTTPS setup is provided:** a public deployment needs a reverse proxy ([DEPLOYMENT §5](DEPLOYMENT.md#5-serving-on-a-real-server-https)).

## 8. Not verified

Reported honestly as **not checked**, because the infrastructure wasn't available:

- a second physical machine (the clean run used a fresh clone and isolated Compose project on the same machine);
- Linux and macOS hosts, and ARM64 (Apple Silicon); all base images publish ARM64 variants, and CPU-only PyTorch has ARM64 wheels, but the build has never been run there;
- performance on a 4-core host (measured p95 0.64 s per answer on a 32-core host; the target is < 3 s on 4 cores);
- a real reverse proxy with HTTPS;
- accessibility with real screen-reader users (automated axe-core checks only: 0 WCAG 2.2 AA violations).

## 9. Decisions for the owner

Decision 1 is settled; 2–6 are still open.

| # | Decision | Why it matters | Options |
|---|---|---|---|
| 1 | **Real LLM provider** (decision D1, raised at the end of the project as agreed) ✅ **Decided 2026-10-17: keep the mock for this release.** | Template feedback is honest but generic. A real model would write feedback specific to each answer. | Keep the mock; or pick a hosted provider (needs an API key, has per-call cost, and **sends candidate answers to a third party**, which users must be told about); or a local model (no data leaves the machine, but needs far more RAM/GPU). The code is ready: one new provider class, wired through Compose ([LLM_INTEGRATION_GUIDE §7](LLM_INTEGRATION_GUIDE.md#7-configuration-and-changing-the-provider)). |
| 2 | **Licence for the application code** | Without one, others may not legally reuse the code, which matters for a teaching project. | e.g. MIT or Apache-2.0. The datasets keep their own licences ([DATASET_FEASIBILITY](DATASET_FEASIBILITY.md)). |
| 3 | **Logo tagline "Get Hired"** | It conflicts with the product's positioning as a practice tool that doesn't predict hiring. | Keep it, or use a variant without the tagline. |
| 4 | **Hosting and CI** | There's no shared remote or CI yet, so CONTRIBUTING's review steps can't run. | e.g. GitHub with a workflow running the checks in [CONTRIBUTING §6](CONTRIBUTING.md#6-run-validation). |
| 5 | **Model card commit** | The model card records `git_commit: "7f677bc+wip"`, since it was trained before Phase 4 was committed. The model itself is fine and reproducible. | Retrain once at a clean commit (about 6 minutes) to get an exact commit hash, or leave it as documented. |
| 6 | **Commercial use** | The training data is CC BY-SA 3.0 (SemEval) and the evaluation-only set is GPL (Mohler). | Legal review before any commercial use ([PRD §9](PRD.md#9-constraints-and-assumptions)). |

## 10. Reproducing this validation

From an empty folder, on any machine with Docker:

```bash
git clone <repo-url> intervo-check
cd intervo-check
cp .env.example .env
```

Set `POSTGRES_PASSWORD` in `.env` (and `FRONTEND_PORT` if 3000 is taken), then:

```bash
docker compose -p intervo-check build --no-cache --pull
```

```bash
docker compose -p intervo-check up -d --wait
```

```bash
docker compose -p intervo-check --profile e2e run --rm e2e
```

```bash
docker compose -p intervo-check --profile test run --rm --build backend-test
```

Clean up afterwards (this deletes only the check's own containers, volumes and data):

```bash
docker compose -p intervo-check down -v
```
