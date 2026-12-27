# Contributing to Intervo.

How to make a change to Intervo that works, is tested, and keeps the docs honest. Every command here was run on this repository in Phase 8 (2026-10-16).

> **Repository status.** The project has no shared remote, CI pipeline or code licence yet (owner decisions). The review steps below describe the workflow to use once it's hosted on a platform such as GitHub or GitLab.

## 1. Set up the project

You need **Docker** and **Git**. Node.js 22 is only needed to run frontend checks outside Docker.

```bash
git clone <repo-url> intervo
cd intervo
cp .env.example .env
```

Set `POSTGRES_PASSWORD` in `.env` to a long random value, then:

```bash
docker compose up --build -d --wait
```

Open http://localhost:3000. If something fails, see [Tutorial 01](tutorials/01-first-time-setup.md) and [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## 2. Create a working branch

Never work directly on `main` in a shared repository. Branch from an up-to-date `main`:

```bash
git switch main
git pull
git switch -c feature/short-description
```

Name branches by kind: `feature/…`, `fix/…`, `docs/…`, `ml/…` (model or data changes).

## 3. Understand the conventions

**Backend (Python 3.12, FastAPI)**

- Each module in `backend/app/` follows `router.py` (HTTP only) → `service.py` (rules) → `models.py` (tables), with Pydantic `schemas.py`. Imports only go downward. Read [ARCHITECTURE.md](ARCHITECTURE.md#3-repository-layout).
- Errors are raised as `AppError(status, code, message)` ([`core/errors.py`](../backend/app/core/errors.py)), so clients always get `{"error": {code, message, request_id}}`. Never return stack traces.
- **Never log** passwords, cookies, tokens, CV text or answers. Log IDs and counts instead.
- Ruff enforces style, imports, common bugs and security lints (`E, F, I, B, UP, S`), with 100-character lines. mypy checks types.
- Database changes always come with an Alembic migration (see [Tutorial 07](tutorials/07-adding-a-new-api-endpoint.md)). A test fails if models and migrations disagree.

**Frontend (Next.js 16, React 19, TypeScript)**

- Pages live in `frontend/src/app/`, reusable pieces in `src/components/`, and every API call goes through the typed client in [`src/lib/api.ts`](../frontend/src/lib/api.ts).
- Use the building blocks in [`components/ui.tsx`](../frontend/src/components/ui.tsx) so focus styles, contrast and spacing stay consistent.
- Next.js 16 changed several APIs. Check `frontend/node_modules/next/dist/docs/` before using one you're not sure about. For example, pages that read URL parameters need a `Suspense` boundary.

**Everyone**

- `.editorconfig` sets UTF-8, LF line endings and indentation. Most editors apply it automatically.
- Keep the **four evaluation layers separate**: deterministic metrics, NLP, ML and generated feedback. Never present a heuristic as the ML model, or generated text as a measurement ([ADR-0008](decisions/0008-scoring-contract.md)).
- Never use protected characteristics (age, gender, ethnicity, and so on) in anything that scores answers. Intervo is a practice tool, not a hiring system.

## 4. Make your change

Small, focused changes are easier to review. Typical paths:

| Change | Start here |
|---|---|
| New API endpoint | [Tutorial 07](tutorials/07-adding-a-new-api-endpoint.md) |
| New feature across backend and frontend | [Tutorial 08](tutorials/08-adding-a-new-feature.md) |
| New or edited interview questions | `backend/app/questions/bank/*.yaml` ([ADR-0007](decisions/0007-curated-question-bank.md)); the bank is validated at start-up and in `test_questions.py` |
| New skills in the taxonomy | `backend/app/nlp/data/skills.yaml` |
| Retrain or change the ML model | [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md); a new model must beat both baselines and gets a new version folder |
| A real LLM provider | [LLM_INTEGRATION_GUIDE.md](LLM_INTEGRATION_GUIDE.md); needs an owner decision first ([ADR-0002](decisions/0002-mock-llm-provider-first.md)) |

**Question review checklist** (for any new or edited bank question):

- [ ] It tests something a real interviewer for that role would ask, at the stated seniority.
- [ ] Every rubric point is a distinct idea, with keywords that a correct answer would actually use (include common word forms).
- [ ] Technical questions have a `reference_answer` that covers every rubric point in plain words.
- [ ] Nothing in the text, rubric or reference depends on a protected characteristic or on personal circumstances.
- [ ] `docker compose --profile test run --rm backend-test pytest tests/test_questions.py` passes.

Rebuild and try it in the browser:

```bash
docker compose up --build -d --wait
```

## 5. Add tests

Every behaviour change needs a test that would fail without it.

- **Backend:** add to the matching file in `backend/tests/` (for example `test_interviews.py`). Tests run against a real PostgreSQL test database, so you can test locks, constraints and JSONB. Use helpers from [`conftest.py`](../backend/tests/conftest.py) such as `register` and the `CSRF` header.
- **Frontend:** add a Vitest + Testing Library test in a `__tests__/` folder next to the code. Fake `fetch`; don't call a real backend.
- **End-to-end:** extend [`e2e/tests/full-journey.spec.ts`](../e2e/tests/full-journey.spec.ts) only for flows that cross many screens.

What each kind of test proves: [TESTING_GUIDE.md](TESTING_GUIDE.md).

## 6. Run validation

Run all of these before asking for review. They're the same checks used to verify every phase.

```bash
docker compose --profile test run --rm backend-test
```

```bash
docker compose --profile test run --rm backend-test sh -c "ruff check . && ruff format --check . && mypy app ml"
```

```bash
cd frontend && npm ci && npm run lint && npm run typecheck && npm test
```

```bash
docker compose --profile e2e run --rm e2e
```

The e2e test needs the app running with `APP_ENV=development` (the default in `.env.example`).

Before committing new files, check that `.gitignore` isn't hiding any source file (this must print nothing; in Phase 8 it caught two YAML files that had never been committed):

```bash
git ls-files --others --ignored --exclude-standard backend/app frontend/src | grep -v __pycache__
```

**Report results honestly.** If a check fails or you couldn't run it, say so in your review request. Never describe a test as passing unless you saw it pass.

## 7. Update the documentation

Docs are part of the change, not a follow-up. Use this checklist:

- [ ] Changed an endpoint or schema → [API_GUIDE.md](API_GUIDE.md)
- [ ] Changed a table or added a migration → [DATABASE_DESIGN.md](DATABASE_DESIGN.md)
- [ ] Changed scoring or feedback → [SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md), and bump `METHODOLOGY_VERSION` in [`evaluation/pipeline.py`](../backend/app/evaluation/pipeline.py) if old reports would no longer be comparable
- [ ] Changed the model, data or features → [ML_METHODOLOGY.md](ML_METHODOLOGY.md) with the **measured** numbers from `metrics.json`
- [ ] Added an environment variable → [`.env.example`](../.env.example) and [DEPLOYMENT.md](DEPLOYMENT.md)
- [ ] Changed a Docker service → [DOCKER_GUIDE.md](DOCKER_GUIDE.md) and [SYSTEM_DIAGRAM.md](SYSTEM_DIAGRAM.md)
- [ ] Made a significant design choice → a new ADR in [`decisions/`](decisions/README.md)
- [ ] Fixed a problem others may hit → [TROUBLESHOOTING.md](TROUBLESHOOTING.md), marked verified only if you checked the fix
- [ ] New term students may not know → [GLOSSARY.md](GLOSSARY.md)

Rules: don't document features that don't exist, don't invent paths, endpoints or metrics, and link to the real source files.

## 8. Submit for review

1. Commit with a short imperative subject line that says what changed, for example `Add question export endpoint`. Explain *why* in the body when it isn't obvious.
2. Push your branch and open a pull request (or merge request) against `main`.
3. In the description, include: what changed and why, how you tested it (the commands above and their actual results), the docs you updated, and any known limitations.
4. Address review comments with new commits; don't rewrite history others have already reviewed.

Reviewers check correctness, tests, security and privacy (see [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md)), and that the docs still match the code.
