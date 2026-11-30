# FAQ

Answers describe Intervo as it is today (Phase 8, the first release candidate). Links lead to the full explanations.

### How do I start Intervo?
Install Docker, copy `.env.example` to `.env`, set `POSTGRES_PASSWORD`, then run `docker compose up --build -d --wait` and open http://localhost:3000. Step by step: [Tutorial 01](tutorials/01-first-time-setup.md).

### Can it run without an LLM API key?
Yes. In fact, **no LLM is connected at all** yet. Written feedback comes from a template-based mock provider and is labelled "Template feedback" ([LLM_INTEGRATION_GUIDE](LLM_INTEGRATION_GUIDE.md)). No API key of any kind is needed.

### Does it need a GPU?
No. The embedding model and the trained classifier run on the CPU. Answer evaluation takes about 0.5 s, and training a model about 6 minutes ([ML_METHODOLOGY §7](ML_METHODOLOGY.md#7-reproducing-the-experiment)).

### Does it need the internet?
Only to **build** the Docker images (base images, packages, and the embedding model, which is baked in) and to download the training datasets. The running app works offline and sends nothing to outside services.

### Where is my data stored?
On your machine, in two Docker volumes: `intervo_pgdata` (the database: account, profile, CV details, jobs, interviews, answers, evaluations, reports) and `intervo_uploads` (CV files, readable only by the app's user). Your CV's full text isn't stored, only the extracted fields ([DATABASE_DESIGN](DATABASE_DESIGN.md)).

### How is an answer evaluated?
Through four separate, labelled layers: **measured** (key-point keyword coverage, length, examples), **language analysis** (semantic relevance), **ML estimate** (correct / partial / incorrect vs a reference answer, technical questions only), and **template feedback**. They're never blended into one score. Every formula is in [SCORING_AND_FEEDBACK](SCORING_AND_FEEDBACK.md).

### Does Intervo predict whether I'll get hired?
No. It's a practice tool. It doesn't judge personality, intelligence, honesty or "hireability", and it never uses personal characteristics.

### How accurate is the ML estimate?
Moderately. On questions it has never seen it scores macro-F1 0.53 (the best simple baseline gets 0.41), and its "partial" verdicts are right only about a third of the time. It was trained on school-science answers, not interview answers. Treat it as a hint ([ML_METHODOLOGY](ML_METHODOLOGY.md)).

### Why does my progress chart leave out some interviews?
Charts only compare interviews scored with the **same method version** (and, for the ML chart, the same model version). Interviews scored with an older method still have their reports, but aren't plotted against newer ones ([SCORING_AND_FEEDBACK §7](SCORING_AND_FEEDBACK.md#7-comparing-sessions)).

### How do I train a new ML model?
`docker compose --profile ml run --rm ml python -m ml.train`, after downloading the data. Full walkthrough: [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md).

### How do I change the LLM provider?
Only `mock` exists today. Adding a real provider means one new class plus configuration. The steps, and the privacy implications, are in [LLM_INTEGRATION_GUIDE §7](LLM_INTEGRATION_GUIDE.md#7-configuration-and-changing-the-provider).

### How do I reset development data?
`docker compose down -v` deletes **all** data (both volumes), then `docker compose up -d --wait` starts fresh. To remove just your own data, use **Settings → Delete account** in the app.

### How do I back up the database?
See [DEPLOYMENT → Backup and restore](DEPLOYMENT.md#backup-and-restore). It uses `pg_dump` and a tar of the uploads volume. The commands avoid shell-specific tricks. In Phase 8 they were tested in Git Bash on Windows, restoring both in place and into a brand-new empty installation.

### How much memory and disk does it need?
Measured: about 0.6–0.85 GB of RAM for the running app (most of it the backend's two models), and about 3.4 GB of disk for the three images, plus Docker's build cache and your data. An x86-64 CPU; ARM64 (Apple Silicon) is expected to work but hasn't been tested. Details: [DEPLOYMENT §1](DEPLOYMENT.md#1-prerequisites).

### How do I deploy on another machine?
Follow [DEPLOYMENT](DEPLOYMENT.md). For a public server, put an HTTPS reverse proxy in front and set `APP_ENV=production` and `COOKIE_SECURE=true`.

### What are the limitations of the scoring?
In short: keyword checks miss points made in other words, similarity rewards being on-topic rather than correct, the ML model was trained on non-interview data, the relevance and strength thresholds weren't calibrated, and the feedback text comes from templates. The full list is in every report ("How this report works") and in [SCORING_AND_FEEDBACK](SCORING_AND_FEEDBACK.md).

### Is there demo data?
No. Intervo doesn't create fake interviews or scores: every chart shows your real practice history.
