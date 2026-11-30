# Learning Path

A route through Intervo for college students, in twelve stages. Each stage builds on the previous one, so you never need to understand the whole codebase at once. Budget about **1–3 hours per stage**: 30–60 minutes of reading, the rest doing.

**Before you start:** complete [Tutorial 01](tutorials/01-first-time-setup.md) so Intervo is running at http://localhost:3000. Every command below was run on this repository in Phase 8 (2026-10-16), and the expected outputs are real.

Each stage has the same six parts: **understand first**, **files to inspect**, **docs to read**, **commands to run**, **exercise**, and **check your result**.

Unknown word? Look it up in the [Glossary](GLOSSARY.md).

| Stage | Topic | Main skill |
|---|---|---|
| 1 | [Understanding the product](#stage-1-understanding-the-product) | reading requirements |
| 2 | [Basic web architecture](#stage-2-basic-web-architecture) | following a request |
| 3 | [React and Next.js](#stage-3-react-and-nextjs) | frontend components |
| 4 | [Python and FastAPI](#stage-4-python-and-fastapi) | backend endpoints |
| 5 | [REST APIs and databases](#stage-5-rest-apis-and-database-concepts) | HTTP + SQL |
| 6 | [Docker and deployment](#stage-6-docker-and-deployment) | containers, volumes |
| 7 | [Pandas and NumPy](#stage-7-data-analysis-with-pandas-and-numpy) | exploring a dataset |
| 8 | [NLP fundamentals](#stage-8-nlp-fundamentals) | text to numbers |
| 9 | [Supervised ML](#stage-9-supervised-ml) | features, models |
| 10 | [Evaluation and reproducibility](#stage-10-model-evaluation-and-reproducibility) | honest metrics |
| 11 | [LLM integration](#stage-11-llm-integration-and-structured-outputs) | validated outputs |
| 12 | [Testing, security, maintainability](#stage-12-testing-security-and-maintainability) | quality |

---

## Stage 1: Understanding the product

**Understand first.** What problem Intervo solves, who it's for, and what it deliberately does *not* do (it's a practice tool, not a hiring system).

**Files to inspect.** [`README.md`](../README.md), the pages in [`frontend/src/app/`](../frontend/src/app/) (one folder per screen).

**Docs to read.** [PRD.md](PRD.md) sections 1–4, [FAQ.md](FAQ.md).

**Commands.**

```bash
docker compose ps
```

Then use the app as a candidate: sign up, upload a CV (optional), add a job, complete a 3-question interview, open the report and the progress page.

**Exercise.** Write down the five screens you visited and, for each, one requirement from the PRD it satisfies.

**Check your result.** Every screen you listed should appear in the PRD's user journeys. If you found a screen the PRD doesn't mention, or a requirement no screen covers, that's a real finding worth reporting.

## Stage 2: Basic web architecture

**Understand first.** A browser talks to a frontend server; the frontend forwards API calls to a backend; the backend talks to a database. Each of Intervo's three parts runs in its own container.

**Files to inspect.** [`frontend/src/app/api/[...path]/route.ts`](../frontend/src/app/api/[...path]/route.ts) (the proxy, about 90 lines), [`backend/app/main.py`](../backend/app/main.py).

**Docs to read.** [ARCHITECTURE.md](ARCHITECTURE.md) sections 1 and 6, [SYSTEM_DIAGRAM.md](SYSTEM_DIAGRAM.md) diagram 1.

**Commands.**

```bash
curl -s http://localhost:3000/api/health/live
```

```bash
curl -s http://localhost:3000/api/health/ready
```

**Exercise.** Open the browser's developer tools (F12) → Network tab, then click through the dashboard. Pick one `/api/...` request and find the endpoint that served it in `backend/app/*/router.py`.

**Check your result.** `live` returns `{"status":"ok"}`. `ready` returns `"database":"ok"`, `"migrations":"ok"` and the loaded model version, `20261016-random_forest`. The request you picked has a matching `@router.get` or `@router.post` line.

## Stage 3: React and Next.js

**Understand first.** A React component is a function that returns UI. Next.js maps folders to URLs: `src/app/progress/page.tsx` is `/progress`. Components marked `"use client"` run in the browser.

**Files to inspect.** [`src/app/progress/page.tsx`](../frontend/src/app/progress/page.tsx) → [`src/components/progress.tsx`](../frontend/src/components/progress.tsx), [`src/lib/api.ts`](../frontend/src/lib/api.ts), [`src/lib/labels.ts`](../frontend/src/lib/labels.ts).

**Docs to read.** [Tutorial 08](tutorials/08-adding-a-new-feature.md) (the progress page, built step by step).

**Commands** (needs Node.js 22):

```bash
cd frontend
npm ci
npm test
```

**Exercise.** In `labels.ts`, change the label `"Problem solving"` under `COMPETENCY_LABELS` to `"Problem-solving"`. Run `npm test` again, then rebuild with `docker compose up --build -d frontend` and look at a report.

**Check your result.** Tests still pass (no test depends on that exact text) and the new label appears in reports and on the progress page. Undo the change with `git restore frontend/src/lib/labels.ts`.

## Stage 4: Python and FastAPI

**Understand first.** A FastAPI endpoint is a Python function with a decorator. Type hints on its parameters tell FastAPI what to validate. `Depends(...)` injects things such as the signed-in user and a database session.

**Files to inspect.** [`backend/app/jobs/router.py`](../backend/app/jobs/router.py) (short and typical), [`jobs/schemas.py`](../backend/app/jobs/schemas.py), [`auth/dependencies.py`](../backend/app/auth/dependencies.py).

**Docs to read.** [API_GUIDE.md](API_GUIDE.md), [Tutorial 07](tutorials/07-adding-a-new-api-endpoint.md).

**Commands.** Open the interactive API docs at http://localhost:3000/api/docs and try `GET /api/roles`.

```bash
curl -s http://localhost:3000/api/roles
```

**Exercise.** Find the function that serves `GET /api/roles`. Which Pydantic schema shapes its response? Then call a protected endpoint without signing in:

```bash
curl -s http://localhost:3000/api/jobs
```

**Check your result.** `GET /api/roles` is `list_roles` in `jobs/router.py`, returning `list[RoleOut]`. The unauthenticated call returns `401` with the standard error body `{"error": {"code": ..., "message": ..., "request_id": ...}}`.

## Stage 5: REST APIs and database concepts

**Understand first.** Tables, primary keys, foreign keys, and why an interview is spread over several tables. Migrations change the schema in versioned steps.

**Files to inspect.** [`backend/app/interviews/models.py`](../backend/app/interviews/models.py), [`backend/alembic/versions/`](../backend/alembic/versions/).

**Docs to read.** [DATABASE_DESIGN.md](DATABASE_DESIGN.md) (start with the ER diagram).

**Commands.**

```bash
docker compose exec db psql -U intervo -d intervo -c "\dt"
```

```bash
docker compose exec db psql -U intervo -d intervo -c "\d answers"
```

```bash
docker compose exec db psql -U intervo -d intervo -c "select status, count(*) from interview_sessions group by status;"
```

**Exercise.** Using `\d answers`, find which column links an answer to its question, and what happens to answers when their question is deleted. Then write a query that counts how many answers each interview has (join `answers` → `session_questions`).

**Check your result.** The link is `session_question_id`, with `ON DELETE CASCADE`. Your count should match the number of questions (including follow-ups) shown on that interview's report. Read only: never run `UPDATE` or `DELETE` by hand on real data.

## Stage 6: Docker and deployment

**Understand first.** Images vs. containers, service names as hostnames, published ports, and why volumes keep data when containers are deleted.

**Files to inspect.** [`docker-compose.yml`](../docker-compose.yml), [`backend/Dockerfile`](../backend/Dockerfile), [`backend/docker-entrypoint.sh`](../backend/docker-entrypoint.sh).

**Docs to read.** [DOCKER_GUIDE.md](DOCKER_GUIDE.md), [DEPLOYMENT.md](DEPLOYMENT.md), [SYSTEM_DIAGRAM.md](SYSTEM_DIAGRAM.md) diagram 5.

**Commands.**

```bash
docker compose down
```

```bash
docker compose up -d --wait
```

```bash
docker compose logs --since 5m backend
```

**Exercise.** Before running `down`, note how many interviews you have on the dashboard. Run `down` and `up`. Then list which ports each service publishes to your machine:

```bash
docker compose ps --format "{{.Service}}: {{.Ports}}"
```

**Check your result.** After `up`, you're still signed in and your interviews are all there (they live in the `pgdata` volume). Only `frontend` shows a mapping (`0.0.0.0:3000->3000/tcp`). `db` and `backend` show just `5432/tcp` and `8000/tcp`: those ports exist inside Docker's network but aren't published to your machine.

## Stage 7: Data analysis with Pandas and NumPy

**Understand first.** A DataFrame is a table you can filter, group and count in code. Look at data **before** training anything.

**Files to inspect.** [`backend/ml/datasets.py`](../backend/ml/datasets.py), [`backend/ml/validate_data.py`](../backend/ml/validate_data.py), [`backend/ml/reports/data_validation.md`](../backend/ml/reports/data_validation.md).

**Docs to read.** [DATASET_FEASIBILITY.md](DATASET_FEASIBILITY.md), [ML_PIPELINE_GUIDE.md](ML_PIPELINE_GUIDE.md) steps 1–3.

**Commands** (the first run builds the `ml` image, which takes several minutes):

```bash
docker compose --profile ml run --rm ml python -m ml.download_data
```

```bash
docker compose --profile ml run --rm ml python -c "from ml.datasets import load_semeval; df = load_semeval(); print(df.shape); print(df[df.split == 'train']['label'].value_counts(normalize=True).round(3))"
```

**Exercise.** Find how many distinct questions each split has (`df.groupby('split')['question_id'].nunique()`). Why does the "unseen questions" split need questions that never appear in training?

**Check your result.** The table has 16,003 rows and 8 columns. Training labels are 41.2% `correct`, 33.6% `incorrect`, 25.2% `partial`. Splits: `train` 182 questions, `test-unseen-answers` 182 (the same questions, new answers), `test-unseen-questions` 24, `test-unseen-domains` 46.

## Stage 8: NLP fundamentals

**Understand first.** Tokenization, phrase matching, TF-IDF (lexical) vs. embeddings (semantic), cosine similarity.

**Files to inspect.** [`backend/app/nlp/skills.py`](../backend/app/nlp/skills.py), [`backend/app/evaluation/rubric.py`](../backend/app/evaluation/rubric.py), [`backend/app/ml/embeddings.py`](../backend/app/ml/embeddings.py).

**Docs to read.** [NLP_GUIDE.md](NLP_GUIDE.md).

**Commands.**

```bash
docker compose exec backend python -c "from app.nlp.skills import get_catalog; print(get_catalog().find('Built REST APIs in Python with FastAPI and PostgreSQL; some C++ and React.'))"
```

```bash
docker compose exec backend python -c "from app.ml.embeddings import embed; v = embed(['An index speeds up lookups', 'Indexes make searching faster', 'I like pizza']); print(v.shape, round(float(v[0] @ v[1]), 3), round(float(v[0] @ v[2]), 3))"
```

**Exercise.** Add a sentence of your own to the embedding command that means the same as the first one but shares no words with it. Where does its similarity land between the two numbers you saw?

**Check your result.** Skills printed: `['REST APIs', 'Python', 'FastAPI', 'PostgreSQL', 'C++', 'React']` (and no false "C" from "C++"). Embeddings: shape `(3, 384)`, similarity 0.77 for the paraphrase and 0.095 for pizza. Your sentence should land well above the pizza sentence, even with zero shared words: that's semantic similarity.

## Stage 9: Supervised ML

**Understand first.** Labels, features, training vs. inference, and why a model is only worth using if it beats a simple baseline.

**Files to inspect.** [`backend/app/ml/features.py`](../backend/app/ml/features.py) (the 10 features), [`backend/ml/train.py`](../backend/ml/train.py) (read the docstring first), [`backend/app/ml/inference.py`](../backend/app/ml/inference.py).

**Docs to read.** [ML_PIPELINE_GUIDE.md](ML_PIPELINE_GUIDE.md), [Tutorial 05](tutorials/05-understanding-the-ml-pipeline.md).

**Commands.**

```bash
docker compose exec backend python -c "from app.ml.inference import get_correctness_service as g; s = g(); s.load(); p = s.predict('What does a database index do?', 'An index lets the database find rows without scanning the whole table.', 'It avoids a full table scan so lookups are faster.'); print(p.label, p.method, round(p.expected_correctness, 2))"
```

**Exercise.** Change the answer in that command to something wrong ("An index stores backups of the table") and to something complete. Compare the labels and expected correctness.

**Check your result.** The original answer gives `partial ml_prediction 0.49`. `ml_prediction` means the trained model answered, not the fallback heuristic. A wrong answer should score lower; you may find cases where the model disagrees with you, which is exactly why reports call it an *estimate*.

## Stage 10: Model evaluation and reproducibility

**Understand first.** Cross-validation, held-out test sets, macro-F1, data leakage, and why results must be reproducible.

**Files to inspect.** [`backend/ml/artifacts/answer_correctness/20261016-random_forest/metrics.json`](../backend/ml/artifacts/answer_correctness/20261016-random_forest/metrics.json) and `model_card.json`, [`backend/ml/config.py`](../backend/ml/config.py) (seeds and SHA-256 pins).

**Docs to read.** [ML_METHODOLOGY.md](ML_METHODOLOGY.md), [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md).

**Commands** (about 6 minutes on a CPU):

```bash
docker compose --profile ml run --rm ml python -m ml.train
```

**Exercise.** In `metrics.json`, find the macro-F1 of the random forest and of both baselines on `combined/test-unseen-questions`. Then rerun training and compare the new `ml/reports/last_training_run.json` with the committed version.

**Check your result.** Random forest 0.528, best baseline 0.409. Run with the same data and code, the numbers come out identical (verified in Phase 4). Training writes a new dated artifact folder; `git status` shows it, and you can delete it with `git clean` if you don't want to keep it.

## Stage 11: LLM integration and structured outputs

**Understand first.** An LLM produces text; Intervo never lets that text produce scores. Outputs must match a schema, calls have a timeout and one retry, and user text is treated as data, never as instructions. **No real LLM is connected: a mock fills the templates.**

**Files to inspect.** [`backend/app/llm/provider.py`](../backend/app/llm/provider.py) (`call_provider`), [`backend/app/llm/schemas.py`](../backend/app/llm/schemas.py), [`backend/app/llm/mock.py`](../backend/app/llm/mock.py), the `BrokenProvider` test in [`backend/tests/test_evaluation.py`](../backend/tests/test_evaluation.py).

**Docs to read.** [LLM_INTEGRATION_GUIDE.md](LLM_INTEGRATION_GUIDE.md), [SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md).

**Commands.**

```bash
docker compose --profile test run --rm backend-test pytest tests/test_evaluation.py -q
```

**Exercise.** Read `call_provider`. What happens when the provider returns a dict with a missing field? With an extra field? Write down your prediction, then find the test that checks it.

**Check your result.** All `test_evaluation.py` tests pass. A missing field fails validation; an extra field is rejected too, because the output schemas use `extra="forbid"`. Either way the call is retried once. After two failures the answer and its other three layers are still saved, and the report shows "Written feedback couldn't be generated for this answer" instead of inventing any.

## Stage 12: Testing, security and maintainability

**Understand first.** What unit, integration and end-to-end tests each prove; authentication vs. authorization; why logs must not contain personal data.

**Files to inspect.** [`backend/tests/test_hardening.py`](../backend/tests/test_hardening.py), [`backend/app/auth/`](../backend/app/auth/), [`frontend/next.config.ts`](../frontend/next.config.ts) (security headers), [`e2e/tests/full-journey.spec.ts`](../e2e/tests/full-journey.spec.ts).

**Docs to read.** [TESTING_GUIDE.md](TESTING_GUIDE.md), [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md), [CONTRIBUTING.md](CONTRIBUTING.md).

**Commands.**

```bash
docker compose --profile test run --rm backend-test
```

```bash
docker compose --profile e2e run --rm e2e
```

**Exercise.** Sign up as two different users in two browsers (or one normal and one private window). Copy an interview URL from user A and open it as user B.

**Check your result.** The backend suite and both e2e tests pass. User B gets "not found", not user A's interview: the backend filters every query by the signed-in user, so other people's IDs look exactly like missing ones. The test that proves it for every resource is `test_every_resource_endpoint_hides_other_users_data` in `test_hardening.py`.

---

## Where to go next

- Make a real change following [CONTRIBUTING.md](CONTRIBUTING.md).
- Read the [decision records](decisions/README.md) to see the trade-offs behind each choice.
- When something breaks, use the method in [Tutorial 09](tutorials/09-debugging-common-issues.md).
