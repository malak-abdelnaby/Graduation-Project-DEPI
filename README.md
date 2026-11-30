<p align="center">
  <img src="frontend/public/brand/intervo-logo.png" alt="Intervo logo" width="260">
</p>

# Intervo

Intervo is an AI interview and career-development platform. Candidates build a career profile from their CV, rehearse **text or live voice interviews in English, Arabic or Egyptian Arabic**, get evidence-based feedback from separately labelled techniques (measured metrics, NLP, a trained ML model, an optional local-LLM rubric, and generated explanations), discover matching jobs from legitimate public job APIs, track applications, follow a personal roadmap and ask a career companion for help.

It is a **practice and learning tool**, not a hiring system. It also serves as a fully documented example of a full-stack + NLP + ML application for students.

> **Status: Platform v2 complete (2026-11-23).** Release 1 (phases 1–8) plus the v2 platform: career profile, multilingual UI with RTL, voice interviews, AI rubric assessment, job recommendations and application tracking, roadmap, career companion, avatar and unified dashboard ([tracker](docs/IMPLEMENTATION_PLAN.md#platform-v2), [assessment](docs/PLATFORM_V2_ASSESSMENT.md)). Everything AI runs **locally and is optional**: without Ollama every feature still works with rule-based fallbacks.
>
> **Release 1 (2026-10-16):** Validated from a clean clone ([release readiness report](docs/RELEASE_READINESS.md)). Working today: accounts, CV upload with automatic skill extraction (reviewable), job description analysis with a CV comparison, complete text mock interviews (personalised questions, follow-ups, resume, history), and a **trained answer-correctness model** (macro-F1 0.53 on unseen questions vs 0.41 for the best baseline; see [ML_METHODOLOGY](docs/ML_METHODOLOGY.md)) loaded by the backend. Every answer is evaluated through four separately labelled layers (measured keyword coverage, NLP relevance, the ML estimate, and template feedback), and each completed interview gets a saved report ([how scoring works](docs/SCORING_AND_FEEDBACK.md)). A progress page shows trends across interviews, comparing only like with like. See [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md).

## Quick start

You only need **Docker** (Docker Desktop on Windows/macOS, Docker Engine + Compose plugin on Linux). No Python or Node.js installation is required.

```bash
git clone <your-repo-url> intervo
cd intervo
cp .env.example .env
```

Open `.env` and set `POSTGRES_PASSWORD` to a long random value (letters and digits). Then start everything:

```bash
docker compose up --build -d
```

The first build takes a few minutes. When it finishes, open **http://localhost:3000**.

**Optional: local AI.** Install [Ollama](https://ollama.com), run `ollama pull qwen3.5:4b`, set `LLM_PROVIDER=ollama` in `.env`, and restart with `docker compose up -d`. A GPU with 8 GB is enough. Details: [LLM_INTEGRATION_GUIDE](docs/LLM_INTEGRATION_GUIDE.md). Speech recognition (faster-whisper) is built into the backend image and needs no setup.

Check that every service is healthy:

```bash
docker compose ps
```

All three services (`db`, `backend`, `frontend`) should show `(healthy)`. For a step-by-step walkthrough, see [docs/tutorials/01-first-time-setup.md](docs/tutorials/01-first-time-setup.md).

## Using Intervo

1. **Sign up** at http://localhost:3000. Switch between English and العربية at any time (the layout turns right-to-left).
2. **Profile:** upload a PDF or Word CV, check and correct what was extracted, and set your target roles and job preferences.
3. **Jobs:** choose a predefined role or paste a job description. You'll see which required skills your CV mentions.
4. **Interviews → New interview:** pick the job, the type (technical, behavioural, HR or mixed), text or **voice**, the language, difficulty and length. In voice mode the interviewer speaks, you answer out loud, and you can correct the transcript before sending.
5. **Report:** key points, relevance, the ML estimate, AI rubric scores with quoted evidence (when a model is connected), audio observations for spoken answers, skill gaps and free learning resources. Every value is labelled with how it was produced.
6. **Opportunities and Applications:** ranked openings from public job APIs with the reasons behind each score; save, track and prepare for them with a tailored interview.
7. **Roadmap, Progress, Assistant:** a personal plan with milestones, trends across interviews, and a career companion (text or voice) that can open the right page for you.

Questions? See the [FAQ](docs/FAQ.md).

## What's inside

| Folder | What it is |
|---|---|
| [`frontend/`](frontend/) | Next.js + React + TypeScript web app (what users see) |
| [`backend/`](backend/) | Python FastAPI API: accounts, CV parsing, NLP, question bank, interviews, speech recognition, evaluation, ML inference, local LLM tasks, job recommendations, roadmap, assistant |
| [`backend/ml/`](backend/ml/) | Reproducible ML training pipeline, data reports and the exported model |
| [`docs/`](docs/README.md) | All documentation, decision records and tutorials |
| [`docker-compose.yml`](docker-compose.yml) | Defines and connects the three services |

## Common commands

| Task | Command |
|---|---|
| Start / rebuild | `docker compose up --build -d` |
| Stop (keeps data) | `docker compose down` |
| View logs | `docker compose logs -f backend` |
| Run backend tests | `docker compose --profile test run --rm backend-test` |
| Run frontend tests | `cd frontend && npm ci && npm test` (needs Node.js 22) |
| Learn the codebase step by step | [docs/LEARNING_PATH.md](docs/LEARNING_PATH.md) |
| Run browser (e2e) tests | `docker compose --profile e2e run --rm e2e` (app must be running) |
| API docs (interactive) | http://localhost:3000/api/docs |
| Retrain the ML model | `docker compose --profile ml run --rm ml python -m ml.train` (see [Tutorial 06](docs/tutorials/06-training-and-evaluating-a-model.md)) |

More in [docs/DOCKER_GUIDE.md](docs/DOCKER_GUIDE.md). Deploying to another machine, backups: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Documentation

Start at **[docs/README.md](docs/README.md)**. It lists every guide and a recommended reading order.

## Important limitations

- **AI quality depends on the local model.** `qwen3.5:4b` is small enough for an 8 GB GPU; its rubric scores vary somewhat between runs and are labelled as AI estimates, never as facts ([ADR-0012](docs/decisions/0012-ai-rubric-assessment.md)). Without a model, feedback comes from clearly labelled templates.
- **Arabic question translations are machine-generated** and not yet reviewed by a native speaker; rubrics and reference answers stay English.
- Job listings come from free public APIs (mostly remote and tech roles); coverage for a given country or field may be thin. Adzuna and Jooble can be added with free keys.
- Verified on Windows 11 + Docker Desktop (x86-64) only; Linux and ARM64 (Apple Silicon) are expected to work but untested.
- The ML model is trained on academic short-answer grading data (school science), not real interview answers, and its accuracy is moderate ([ML_METHODOLOGY](docs/ML_METHODOLOGY.md#6-limitations-and-potential-bias)).

## Licence

The application code licence hasn't been chosen yet (owner decision). Every dependency, model, font and data source and its licence is listed in [docs/LICENSING.md](docs/LICENSING.md).
