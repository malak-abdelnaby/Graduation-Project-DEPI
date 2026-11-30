# Intervo Documentation

**Intervo** is an AI interview and career-development platform. You build a career profile from your CV, rehearse text or voice interviews in English, Arabic or Egyptian Arabic, and get feedback from clearly separated techniques: measured metrics, NLP, a trained machine-learning model, an optional local-LLM rubric, and generated explanations. It also recommends jobs from public job APIs, tracks applications, builds a roadmap and offers a career companion.

It is a **learning and practice tool**, not a hiring system. It is also built to be read: students can use the codebase to see how a real full-stack, NLP and ML application fits together.

> **Project status: Platform v2 complete (2026-11-23).** Tested with 295 backend, 33 frontend and 2 browser tests, plus a live smoke test with the local model. What changed and why: [PLATFORM_V2_REPORT.md](PLATFORM_V2_REPORT.md). Release-1 validation: [RELEASE_READINESS.md](RELEASE_READINESS.md).

## Main technologies

Next.js 16 + React 19 + TypeScript + Tailwind 4 · Python 3.12 + FastAPI · PostgreSQL 17 + SQLAlchemy + Alembic · spaCy · scikit-learn · sentence-transformers (MiniLM, multilingual MiniLM) · faster-whisper · Ollama (optional, `qwen3.5:4b`) · Docker Compose. Without Ollama, generated text comes from labelled templates ([ADR-0002](decisions/0002-mock-llm-provider-first.md), [ADR-0009](decisions/0009-local-llm-ollama.md)).

## Getting started

1. [Tutorial 01: First-time setup](tutorials/01-first-time-setup.md): get Intervo running
2. [Tutorial 02: Understanding the codebase](tutorials/02-understanding-the-codebase.md): where everything lives
3. [Tutorial 03: Running and exploring the application](tutorials/03-running-the-application.md): use it and follow a request
4. [Tutorial 04: Following an interview request](tutorials/04-following-an-interview-request.md): one answer, end to end
5. [Tutorial 05: Understanding the ML pipeline](tutorials/05-understanding-the-ml-pipeline.md): from data to prediction
6. [Tutorial 06: Training and evaluating a model](tutorials/06-training-and-evaluating-a-model.md): reproduce and experiment
7. [Tutorial 07: Adding a new API endpoint](tutorials/07-adding-a-new-api-endpoint.md): extend the backend safely
8. [Tutorial 08: Adding a new feature end to end](tutorials/08-adding-a-new-feature.md): the progress page as a worked example
9. [Tutorial 09: Debugging common issues](tutorials/09-debugging-common-issues.md): a method, plus the tools to apply it

**Students:** follow the [Learning Path](LEARNING_PATH.md), twelve stages from "what does the product do" to testing and security, each with files to read, commands to run and an exercise. Unknown term? See the [Glossary](GLOSSARY.md).

Questions? Start with the [FAQ](FAQ.md).

## Read in this order

1. [PRD.md](PRD.md): what Intervo does and for whom
2. [ARCHITECTURE.md](ARCHITECTURE.md): how the pieces fit together
3. [SYSTEM_DIAGRAM.md](SYSTEM_DIAGRAM.md): five diagrams of the real system (architecture, data flow, interview sequence, ML training, Docker)
4. [decisions/](decisions/README.md): why each major choice was made
5. [DOCKER_GUIDE.md](DOCKER_GUIDE.md): images, containers, networking, volumes, using Intervo as the example
6. [DATABASE_DESIGN.md](DATABASE_DESIGN.md): tables, keys, migrations
7. [API_GUIDE.md](API_GUIDE.md): every endpoint, errors, idempotency
8. [DEPLOYMENT.md](DEPLOYMENT.md): running on another machine, backups
9. [DATASET_FEASIBILITY.md](DATASET_FEASIBILITY.md): where the ML training data comes from, and its limits
10. [NLP_GUIDE.md](NLP_GUIDE.md): tokens, TF-IDF, embeddings, and what similarity can't tell you
11. [ML_PIPELINE_GUIDE.md](ML_PIPELINE_GUIDE.md): the pipeline step by step, with every ML term explained
12. [ML_METHODOLOGY.md](ML_METHODOLOGY.md): the model's task, data, results and limitations (measured numbers)
13. [SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md): exactly how every value in a report is calculated
14. [LLM_INTEGRATION_GUIDE.md](LLM_INTEGRATION_GUIDE.md): the local LLM, AI tasks and their fallbacks, prompt injection
15. [TESTING_GUIDE.md](TESTING_GUIDE.md): every kind of test, how to run it, and what it proves
16. [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md): how accounts, CVs, answers and recordings are protected
17. [CONTRIBUTING.md](CONTRIBUTING.md): how to make, test, document and submit a change
18. [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md): how the project was built, phase by phase
19. [RELEASE_READINESS.md](RELEASE_READINESS.md): release-1 clean-environment validation and open decisions
20. [PLATFORM_V2_ASSESSMENT.md](PLATFORM_V2_ASSESSMENT.md) and [PLATFORM_V2_REPORT.md](PLATFORM_V2_REPORT.md): the v2 audit, and what was built, tested and left open

Reference at any time: [GLOSSARY.md](GLOSSARY.md), [FAQ.md](FAQ.md), [TROUBLESHOOTING.md](TROUBLESHOOTING.md), [LICENSING.md](LICENSING.md) (every dependency, model, font and data source, and its licence).

## When something fails

1. `docker compose ps`: is every service `(healthy)`?
2. `docker compose logs backend`: read the last lines. Error responses include a `request_id` you can search for.
3. See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) (verified fixes) and [Tutorial 09](tutorials/09-debugging-common-issues.md).
