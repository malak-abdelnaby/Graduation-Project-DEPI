# Database Design

> **Scope:** this describes the tables that **exist now**: 17 tables, migrations `0001`–`0004`. Platform v2 (migration `0004`) added 7 tables and new columns on 6 existing ones; see [Platform v2 tables](#platform-v2-tables).

Intervo uses **PostgreSQL**. The backend talks to it through **SQLAlchemy** (an ORM: Python classes map to tables), and **Alembic** versions every schema change.

## Entity relationship diagram

```mermaid
erDiagram
    users ||--o{ auth_sessions : "has (0..many)"
    users ||--|| candidate_profiles : "has exactly one"
    users ||--o| cv_documents : "has at most one"
    users ||--o{ job_targets : "saves"
    users ||--o{ interview_sessions : "runs"
    job_targets |o--o{ interview_sessions : "targeted by (SET NULL on delete)"
    cv_documents |o--o{ interview_sessions : "personalises (SET NULL on delete)"
    interview_sessions ||--o{ session_questions : "contains"
    session_questions |o--o{ session_questions : "parent of follow-up"
    session_questions ||--o| answers : "answered by (max one)"
    answers ||--o| evaluations : "evaluated by (max one)"
    interview_sessions ||--o| session_reports : "summarised by (max one)"
    users ||--o{ career_roadmaps : "plans"
    career_roadmaps ||--o{ roadmap_milestones : "contains"
    users ||--o{ assistant_conversations : "talks in"
    assistant_conversations ||--o{ assistant_messages : "contains"
    users ||--o{ job_applications : "tracks"
    job_listings |o--o{ job_applications : "tracked as (SET NULL on delete)"
    job_targets |o--o{ job_applications : "practised via"

    users {
        uuid id PK
        varchar(320) email UK "stored lower-case"
        varchar(255) password_hash "argon2id, never the password"
        timestamptz created_at
        timestamptz updated_at
    }
    auth_sessions {
        uuid id PK
        uuid user_id FK "ON DELETE CASCADE, indexed"
        varchar(64) token_hash UK "SHA-256 of the cookie"
        timestamptz created_at
        timestamptz last_seen_at
        timestamptz expires_at "indexed"
    }
    candidate_profiles {
        uuid id PK
        uuid user_id FK,UK "ON DELETE CASCADE; unique = one profile per user"
        varchar(100) display_name
        varchar(150) target_role "nullable"
        varchar(20) seniority "nullable; CHECK in (intern..lead)"
        timestamptz created_at
        timestamptz updated_at
    }
    cv_documents {
        uuid id PK
        uuid user_id FK,UK "one CV per user"
        varchar original_filename "display only"
        varchar file_type "CHECK pdf or docx"
        int size_bytes
        varchar sha256
        varchar storage_key "cv/user/uuid.ext"
        jsonb extracted "parser output, never edited"
        jsonb reviewed "user-corrected, used by interviews"
        varchar extraction_version
    }
    job_targets {
        uuid id PK
        uuid user_id FK "indexed"
        varchar title
        varchar source "CHECK pasted or predefined"
        varchar role_key "for predefined"
        text description "for pasted"
        jsonb analysis
        varchar analysis_version
    }
    interview_sessions {
        uuid id PK
        uuid user_id FK
        uuid job_target_id FK "nullable"
        uuid cv_document_id FK "nullable"
        varchar status "CHECK draft, in_progress, completed, abandoned"
        varchar interview_type "CHECK technical, behavioral, mixed"
        int num_questions "CHECK 3 to 10"
        varchar seniority
        varchar job_title
        jsonb job_snapshot
        jsonb cv_snapshot "null means no CV used"
        varchar bank_version
        timestamptz started_at
        timestamptz ended_at
        timestamptz last_activity_at
    }
    session_questions {
        uuid id PK
        uuid session_id FK
        int position "unique per session"
        varchar kind "main or follow_up"
        uuid parent_id FK "follow-ups only"
        varchar source "bank, template, follow_up"
        varchar bank_question_id "e.g. be-001"
        varchar question_type
        text text
        jsonb competencies
        jsonb skills
        jsonb rubric_points
        text reference_answer
        text selection_reason
    }
    answers {
        uuid id PK
        uuid session_question_id FK,UK "one answer per question"
        text text
        varchar idempotency_key
        varchar evaluation_status "pending, completed or failed"
        timestamptz submitted_at
    }
    evaluations {
        uuid id PK
        uuid answer_id FK,UK "one per answer"
        varchar methodology_version "e.g. eval-1"
        jsonb metrics "layer 1"
        jsonb nlp "layer 2"
        jsonb ml "layer 3, null if no reference"
        jsonb feedback "layer 4, null if provider failed"
        text feedback_error
        varchar model_version
        varchar llm_provider "e.g. mock-v1"
    }
    session_reports {
        uuid id PK
        uuid session_id FK,UK "one per interview"
        varchar methodology_version
        jsonb content "frozen report"
    }
```

## Tables

### `users`
One row per account. Defined in [`backend/app/auth/models.py`](../backend/app/auth/models.py).

- **`id`**: a UUID primary key. UUIDs (rather than 1, 2, 3…) don't reveal how many users exist, and can't be guessed in URLs.
- **`email`**: unique. The service lower-cases emails before saving ([`normalize_email`](../backend/app/auth/service.py)), so `Ada@Example.com` and `ada@example.com` can't become two accounts.
- **`password_hash`**: an argon2id hash such as `$argon2id$v=19$m=65536,t=3,p=4$...`. The hash includes its own random salt and cost settings. There's no way to turn it back into the password: login works by hashing the attempt and comparing.

### `auth_sessions`
One row per logged-in browser ([ADR-0004](decisions/0004-auth-email-password-sessions.md)).

- The browser holds a random token in the `intervo_session` cookie. The database stores only **`token_hash`** (SHA-256), so someone who reads the database can't log in as anyone.
- **`expires_at`** slides forward while the user is active (refreshed at most every 5 minutes) and is checked on every request.
- Logout deletes the row. A password change deletes the user's **other** rows (logging out other devices).

### `candidate_profiles`
Minimal practice information ([`backend/app/profiles/models.py`](../backend/app/profiles/models.py)). It's deliberately missing age, gender, nationality, photo and address: Intervo doesn't need them, and they must never influence scoring ([ADR-0008](decisions/0008-scoring-contract.md)).

### `cv_documents`
The candidate's current CV ([`backend/app/cv/models.py`](../backend/app/cv/models.py)). The **file** lives on the `uploads` volume, and the row stores where. Two JSON columns keep the parser's output (`extracted`) separate from the user's corrections (`reviewed`), so you can always see what the automatic step produced. **The CV's full text is not stored**: only the structured fields are, which keeps less personal data in the database.

### `job_targets`
A job to practise for ([`backend/app/jobs/models.py`](../backend/app/jobs/models.py)), either a pasted description or a predefined role. A check constraint enforces "pasted ⇒ description present, predefined ⇒ role_key present". `analysis` holds the output of [`jobs/analysis.py`](../backend/app/jobs/analysis.py), and `analysis_version` records which rules produced it.

### `interview_sessions`, `session_questions`, `answers`
One mock interview, its questions in order, and the answers ([`backend/app/interviews/models.py`](../backend/app/interviews/models.py)).

- **Snapshots:** `job_snapshot` and `cv_snapshot` copy the data the interview was built from, and each question copies its text, rubric and reference answer. Deleting the job or CV (their foreign keys use `SET NULL`) or editing the question bank never changes an old interview. `bank_version` records which version of the bank was used.
- **Ordering:** `position` is unique per session. Main questions use 10, 20, 30…, and a follow-up takes its parent's position + 5.
- **One answer per question:** `answers.session_question_id` is unique. Together with `idempotency_key`, this makes double submission impossible ([API_GUIDE §4](API_GUIDE.md#idempotency-why-answers-need-a-key)).
- **Status changes** happen only through [`interviews/state.py`](../backend/app/interviews/state.py). The `status` check constraint also guards the database itself.

### Example: one session

A 3-question technical interview where the first answer was too short:

| table | row |
|---|---|
| `interview_sessions` | `status=completed, interview_type=technical, num_questions=3, bank_version=bank-9bdc041f978a` |
| `session_questions` | pos 10 · main · `be-001` "What is a database index…" |
| `session_questions` | pos 15 · follow_up · parent = pos 10 · "…could you also cover how an index speeds up lookups…" |
| `session_questions` | pos 20 · main · `be-002` "Explain what a database transaction is…" |
| `session_questions` | pos 30 · main · `be-013` "How would you choose between a relational…" |
| `answers` | 4 rows, one per question above, each `evaluation_status=pending` |

### `evaluations` and `session_reports`
Results of the scoring pipeline ([`backend/app/evaluation/models.py`](../backend/app/evaluation/models.py)). Each layer has its **own column**, so a measured number can never be confused with a prediction or generated text ([SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md)). Every row records `methodology_version`, and the ML model and LLM provider versions, so old results stay interpretable. A report is saved once, as JSON, when first requested for a completed interview, and is never rebuilt: it is a snapshot.

## Platform v2 tables

Added by migration `0004` ([`20261122_0004_platform_v2.py`](../backend/alembic/versions/20261122_0004_platform_v2.py)).

| Table | Owned by a user? | What it holds |
|---|---|---|
| `job_listings` | **No**: shared cache | Public job postings fetched from the enabled providers ([ADR-0013](decisions/0013-job-recommendations.md)): title, company, location, `remote_type`, seniority, plain-text description, detected `skills`, salary, `posted_at`, the original `url`, and a multilingual `embedding`. `(provider, external_id)` is unique and `fingerprint` deduplicates the same posting across providers. Old listings are pruned by `last_seen_at`. |
| `job_fetch_log` | No | One row per provider fetch: status, result count and a short error code. It powers the "sources" panel and the refresh cooldown. No candidate data. |
| `job_applications` | Yes | An opening the user tracks: `status` (`recommended, saved, applied, interviewing, rejected, offer, archived`), a `snapshot` of the listing (so it survives listing pruning), the `match` at the time, `notes`, and optionally the `job_target_id` made by "Prepare". |
| `career_roadmaps` | Yes | One active roadmap per user (`status` `active` or `archived`): target role, `readiness`, `gaps`, `history` of readiness over time, and `generated_by` (`rules` or the LLM model). |
| `roadmap_milestones` | via roadmap | Ordered milestones: `kind` (`learn, practice, project, interview, reassess`), `status` (`todo, in_progress, done, skipped`), `effort_hours`, `depends_on`, `resources` (from the curated catalogue only) and `exercises`. |
| `assistant_conversations` | Yes | One career-companion conversation: title and language. |
| `assistant_messages` | via conversation | `role` (`user` or `assistant`), `content`, the validated `actions` suggested with a reply, and the `provider` that wrote it. |

New columns on existing tables:

| Table | Columns | Purpose |
|---|---|---|
| `candidate_profiles` | `preferred_language` | `en`, `ar` or `ar-EG`; also the default interview language |
| `cv_documents` | `language`, `analysis_method` | the CV's detected language; whether the AI extraction ran on top of the rules |
| `interview_sessions` | `mode`, `language`, `difficulty`, `duration_minutes` | text or voice; interview language; difficulty; time-boxed interviews (each guarded by a check constraint) |
| `session_questions` | `text_en`, `preface` | the English original of a translated question; a short conversational lead-in |
| `answers` | `input_mode`, `language_detected`, `audio_metrics` | whether the answer was spoken; the detected language; pace, filler and pause measurements (numbers only, never the audio) |
| `evaluations` | `ai_assessment`, `ai_provider` | the AI rubric layer's scores, verified quotes and gaps ([ADR-0012](decisions/0012-ai-rubric-assessment.md)) |

`interview_sessions.interview_type` now also allows `hr`, and `session_questions.source` also allows `ai_follow_up`.

## Keys, constraints and indexes

| Kind | Where | Why |
|---|---|---|
| Primary keys | `id` on every table | Uniquely identify a row |
| Foreign keys | every `user_id` → `users.id`; `session_questions.session_id`; `answers.session_question_id`; … | The database refuses rows pointing to nothing |
| `ON DELETE CASCADE` | everything owned by a user; questions and answers under a session | Deleting a user deletes all their data in one statement |
| `ON DELETE SET NULL` | `interview_sessions.job_target_id`, `interview_sessions.cv_document_id` | Deleting a job or CV keeps past interviews (they have snapshots) |
| Unique | `users.email`, `auth_sessions.token_hash`, `candidate_profiles.user_id`, `cv_documents.user_id`, `answers.session_question_id`, (`session_id`, `position`) | No duplicate accounts, tokens, profiles, CVs, answers or question slots |
| Check | seniority, file type, job source, session status/type/size, question kind/source, evaluation status | Only allowed values, enforced even if the API had a bug |
| Indexes | `auth_sessions.user_id`, `auth_sessions.expires_at`, `job_targets.user_id`, `interview_sessions(user_id, created_at)` (plus the automatic ones on unique columns) | Fast "my things, newest first" queries |

All constraint names follow one convention (`pk_…`, `fk_…`, `uq_…`, `ck_…`, `ix_…`, set in [`backend/app/db/base.py`](../backend/app/db/base.py)), so migrations are predictable.

## Migrations

A **migration** is a small Python script that moves the schema from one version to the next (`upgrade`) and back (`downgrade`). They live in [`backend/alembic/versions/`](../backend/alembic/versions/): `0001` creates users, sessions and profiles, `0002` adds the CV, job and interview tables, `0003` adds evaluations and session reports, and `0004` adds the Platform v2 tables and columns above. Upgrading an existing Phase 2 database that already held real rows to `0002` was tested and worked.

- **Applied automatically** when the backend container starts (`alembic upgrade head` in [`docker-entrypoint.sh`](../backend/docker-entrypoint.sh)).
- **Readiness** reports `"migrations": "pending"` if the database is behind the code.
- **Tested:** `test_models_match_migrations` fails if someone changes a model without writing a migration, and `test_migrations_downgrade_and_upgrade_cleanly` checks that every migration can be undone and re-applied.

### Changing the schema (workflow)

1. Edit or add a model in `backend/app/<module>/models.py`. New model modules must be imported in [`backend/app/db/models.py`](../backend/app/db/models.py).
2. Generate a draft migration against your running database:

   ```bash
   docker compose run --rm --entrypoint alembic -v ./backend:/app backend revision --autogenerate -m "add interviews table"
   ```

   - `--entrypoint alembic` runs Alembic instead of the normal start-up script.
   - `-v ./backend:/app` mounts your source folder, so the generated file appears in your working copy.
   - **Git Bash on Windows:** put `MSYS_NO_PATHCONV=1` in front of the command. Otherwise Git Bash rewrites `/app` into a Windows path and the file is written only inside the throwaway container. (Verified: without it, no file appeared. With it, the file did.)
3. **Read and edit the generated file.** Autogenerate is a helper, not an oracle: it can miss renames, server defaults and data migrations.
4. Rebuild and restart: `docker compose up --build -d`. Then run the tests.

## How a request reaches the database

Each HTTP request gets its own SQLAlchemy **session** (a unit of work) from the `get_db` dependency in [`backend/app/db/session.py`](../backend/app/db/session.py). Services change objects and call `commit()`. If an exception happens, the session is rolled back, so half-finished changes are never saved. All queries go through SQLAlchemy with bound parameters, which prevents SQL injection.

Every query for user data filters by the logged-in user's id (for example `CandidateProfile.user_id == user.id` in [`profiles/router.py`](../backend/app/profiles/router.py)), so one user can never read another's data. `test_users_only_see_their_own_profile` checks this.

## Inspecting the database safely (development)

```bash
docker compose exec db psql -U intervo -d intervo
```

Useful `psql` commands:

```sql
\dt                         -- list tables
\d users                    -- describe a table
SELECT id, email, created_at FROM users;   -- never select password_hash for display
SELECT version_num FROM alembic_version;  -- current migration
\q                          -- quit
```

Prefer **read-only** queries. Change data through the app or a migration, not by hand.

## Deletion and retention

- **Account deletion** (Settings → Delete account, `DELETE /api/auth/account`) removes the user row. Cascades remove sessions, profile, CV row, jobs, interviews, questions and answers, and the service deletes the user's CV files from the `uploads` volume (tested in `test_delete_cv_and_account_remove_files`).
- **CV files** are not kept by default in v2: the file is parsed and then discarded, and only the structured fields stay (`CV_KEEP_FILE=true` keeps it on the `uploads` volume). Replacing or deleting a CV deletes any kept file immediately.
- **Voice recordings** are never stored. Only the transcript (as the answer text) and the numeric `audio_metrics` are kept.
- **Roadmaps, applications and assistant conversations** cascade with the account. Conversations can also be deleted one by one.
- **Job listings** are public postings, not personal data, and are shared by all users; listings not seen for a while are pruned.
- **Unfinished interviews** become `abandoned` after 7 days without activity. Their answers are kept until the user deletes their account.
- **Expired sessions** are deleted when someone tries to use them. A periodic clean-up of never-reused expired sessions isn't implemented yet. They hold no personal data beyond a user id and timestamps.
- **Backups** contain personal data and follow their own retention: see [DEPLOYMENT.md](DEPLOYMENT.md#backup-and-restore).
