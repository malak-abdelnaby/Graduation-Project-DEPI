# System Diagrams

Five diagrams of Intervo **as it is built**, each checked against the code in Phase 8 (2026-10-16). Every box names the real file or service, so you can open it and read along. GitHub renders the Mermaid blocks automatically. In VS Code, install a Mermaid preview extension.

For the reasoning behind the design, read [ARCHITECTURE.md](ARCHITECTURE.md). This page is the picture book.

## 1. High-level architecture

```mermaid
flowchart LR
    U[Browser] -->|"http://localhost:3000"| F

    subgraph F[frontend container: Next.js]
        PAGES["pages<br/>src/app/*/page.tsx"]
        PROXY["API proxy<br/>src/app/api/[...path]/route.ts"]
    end

    PROXY -->|"http://backend:8000/api/*"| B

    subgraph B[backend container: FastAPI]
        MW["middleware<br/>request ID, CSRF header, 6 MB body limit"]
        R["routers<br/>auth, profile, cv, jobs, interviews, reports, health"]
        S["services<br/>business rules"]
        ML["ml/inference.py<br/>random forest + MiniLM"]
        LLM["llm/provider.py<br/>MockLLMProvider"]
        MW --> R --> S
        S --> ML
        S --> LLM
    end

    S -->|"SQL, db:5432"| D[(db container<br/>PostgreSQL 17)]
    S -->|CV files| UP[[volume: uploads]]
    D --- PG[[volume: pgdata]]
```

**In plain words:**

- The browser only ever talks to the **frontend**. Pages are served by Next.js, and anything under `/api/` is forwarded unchanged to the backend by one small route handler. This keeps the login cookie on a single origin, and the backend is never exposed to the outside.
- Inside the **backend**, every request passes the middleware, then a router (HTTP only), then a service (the rules). Only services touch the database, the ML model or the LLM provider.
- The **ML model and the embedding model** are loaded once at start-up ([`main.py`](../backend/app/main.py) `lifespan`), not per request.
- The **LLM box is a mock**: [`llm/mock.py`](../backend/app/llm/mock.py) fills templates. No external AI service is called ([ADR-0002](decisions/0002-mock-llm-provider-first.md)).

## 2. Data flow: from CV and job to a report

```mermaid
flowchart TD
    CV[CV file: PDF or DOCX] --> CHK["cv/file_checks.py<br/>size, type, zip-bomb checks"]
    CHK --> EXT["cv/text_extraction.py<br/>child process, 15 s, 768 MB"]
    EXT --> PAR["cv/parser.py<br/>sections, titles, projects"]
    PAR --> SKL["nlp/skills.py<br/>spaCy PhraseMatcher, 137 skills"]
    SKL --> REV["cv_documents.extracted<br/>+ user corrections in .reviewed"]

    JD[job description or predefined role] --> JA["jobs/analysis.py<br/>required / preferred skills, level"]
    JA --> JT[job_targets.analysis]

    REV --> SEL
    JT --> SEL
    BANK["questions/bank/*.yaml<br/>98 curated questions"] --> SEL["questions/selection.py<br/>+ templates.py"]
    SEL --> SQ["session_questions<br/>text, rubric, reference, reason"]

    SQ --> ANS[answer typed by the candidate]
    ANS --> A[answers]
    A --> EV["evaluation/pipeline.py<br/>4 separate layers"]
    EV --> E[evaluations]
    E --> REP["reports/service.py<br/>built once, then frozen"]
    REP --> SR[session_reports]
    SR --> PROG["reports/progress.py<br/>GET /api/progress"]
```

Boxes in `code font` are tables. Three points matter:

1. **Snapshots.** An interview copies what it used (CV skills, job analysis, each question's rubric and reference answer). Editing your CV later doesn't rewrite old interviews.
2. **Extracted vs. reviewed.** The parser's guess and your corrections are stored separately, so you can always see what the machine got wrong.
3. **Reports are frozen.** A report is built the first time someone opens it (or the progress page needs it) and saved in `session_reports`. Later code changes don't silently change old reports. Each report records its `methodology_version`, and the progress page only compares reports with the same version.

## 3. Interview session sequence

One full interview, as the browser sees it. Every call goes through the Next.js proxy, which is left out to keep the diagram readable.

```mermaid
sequenceDiagram
    autonumber
    actor C as Candidate
    participant UI as Browser
    participant API as FastAPI
    participant DB as PostgreSQL
    participant EV as evaluation pipeline

    C->>UI: choose job, type, number of questions
    UI->>API: POST /api/interviews
    API->>DB: insert interview_sessions (status draft)
    UI->>API: POST /api/interviews/{id}/start
    API->>API: questions/selection.py picks and explains questions
    API->>DB: insert session_questions, status in_progress
    API-->>UI: first question

    loop each question
        C->>UI: type answer
        UI->>API: POST /api/interviews/{id}/answers + Idempotency-Key
        API->>DB: SELECT ... FOR UPDATE (lock this interview)
        alt same Idempotency-Key seen before
            API-->>UI: 200, the stored result (nothing saved twice)
        else new answer
            API->>DB: insert answer
            opt main question (not a follow-up) and rubric coverage below 50%
                API->>DB: insert one follow-up question
            end
            API->>DB: commit (the answer is safe now)
            API->>EV: metrics, NLP, ML, template feedback
            EV->>DB: insert evaluations
            API-->>UI: 201, next question or status completed
        end
    end

    C->>UI: open report
    UI->>API: GET /api/interviews/{id}/report
    API->>DB: session_reports row exists?
    alt first time
        API->>EV: evaluate any answer still pending or failed
        API->>DB: insert session_reports (frozen)
    end
    API-->>UI: report
```

Things to notice:

- **The answer is committed before it's evaluated.** If evaluation crashes, the answer is still saved with `evaluation_status = failed`, and the report step evaluates it again ([`evaluation/service.py`](../backend/app/evaluation/service.py) `ensure_session_evaluated`).
- **The row lock plus the Idempotency-Key** make a double-click or a network retry harmless: the second request waits, then gets the first one's result.
- **States** are checked in one place, [`interviews/state.py`](../backend/app/interviews/state.py): draft → in_progress → completed, or abandoned (by the user, or after 7 days without activity). Any other transition returns `409`.

## 4. ML training pipeline (development time)

This runs on a developer's machine, **not** in the running app. Command: `docker compose --profile ml run --rm ml python -m ml.train` (data download and validation have their own commands; see [ML_PIPELINE_GUIDE](ML_PIPELINE_GUIDE.md)).

```mermaid
flowchart TD
    DL["ml/download_data.py<br/>download, check SHA-256"] --> DATA[("backend/ml/data/<br/>SemEval-2013 Task 7, Mohler 2011<br/>(not committed)")]
    DATA --> VAL["ml/validate_data.py<br/>counts, labels, duplicates"]
    VAL --> VREP["ml/reports/data_validation.md"]
    DATA --> LOAD["ml/datasets.py<br/>tidy tables"]
    LOAD --> FEAT["app/ml/features.py<br/>10 features per answer<br/>(same code used at runtime)"]
    FEAT --> CV["GroupKFold(5) by question<br/>grid search on macro-F1"]
    CV --> M1[majority baseline]
    CV --> M2[TF-IDF threshold baseline]
    CV --> M3[logistic regression]
    CV --> M4[random forest]
    M3 --> PICK{best CV macro-F1}
    M4 --> PICK
    PICK --> TEST["evaluate ONCE on held-out tests<br/>+ Mohler transfer check"]
    M1 --> TEST
    M2 --> TEST
    TEST --> ACC{beats both baselines<br/>on unseen questions?}
    ACC -->|yes| ART["ml/artifacts/answer_correctness/&lt;version&gt;/<br/>model.joblib, model_card.json, metrics.json"]
    ACC -->|no| STOP[not exported]
    ART --> CUR["CURRENT file names the version to load"]
```

**Training vs. inference.** At runtime the backend only does the last step in reverse: [`app/ml/inference.py`](../backend/app/ml/inference.py) reads `CURRENT` (or `MODEL_VERSION` from `.env`), loads `model.joblib`, and predicts. Both sides compute features with the same file, [`app/ml/features.py`](../backend/app/ml/features.py), so training and production can't drift apart. If the artifact is missing or broken, the backend keeps working and labels its estimate `heuristic-v1` instead of pretending it's the model.

Measured results (the RF was selected; macro-F1 0.528 vs 0.409 for the best baseline on unseen questions) are in [ML_METHODOLOGY.md](ML_METHODOLOGY.md).

## 5. Docker services and networking

```mermaid
flowchart LR
    subgraph HOST[your machine]
        BR[browser]
        ENV[".env file"]
    end

    subgraph NET["Docker network intervo_default"]
        FE["frontend<br/>intervo-frontend:local<br/>port 3000"]
        BE["backend<br/>intervo-backend:local<br/>port 8000, uid 10001"]
        DB["db<br/>postgres:17.6-alpine<br/>port 5432"]
    end

    BR -->|"localhost:FRONTEND_PORT → 3000<br/>(the only published port)"| FE
    FE -->|"http://backend:8000"| BE
    BE -->|"db:5432"| DB
    BE --- V1[["uploads → /data/uploads"]]
    DB --- V2[["pgdata → /var/lib/postgresql/data"]]
    ENV -.->|"variables at start-up"| BE
    ENV -.-> DB
```

**Start-up order** comes from health checks, not sleeps:

```mermaid
flowchart LR
    A["db healthy<br/>(pg_isready)"] --> B["backend runs alembic upgrade head,<br/>then healthy when /api/health/ready = 200"]
    B --> C["frontend starts<br/>(healthy when / answers)"]
```

**Optional services** (Compose profiles, never started by a plain `up`):

| Profile | Service | What it does |
|---|---|---|
| `test` | `backend-test` | runs pytest against a separate `intervo_test` database |
| `ml` | `ml` | runs the training pipeline, writing into `./backend/ml` on your machine |
| `e2e` | `e2e` | runs Playwright in Microsoft's browser image against `http://frontend:3000` |

**Why your data survives:** `docker compose down` deletes containers, but the `pgdata` and `uploads` volumes live outside them. Only `docker compose down -v` deletes volumes. Details: [DOCKER_GUIDE.md](DOCKER_GUIDE.md#5-volumes-why-your-data-survives).
