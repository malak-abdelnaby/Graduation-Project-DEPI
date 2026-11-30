# Intervo: Product Requirements Document

- **Version:** 1.0 (Phase 8: release candidate; scope unchanged since Phase 1, status added in §10)
- **Last updated:** 2026-10-16
- **Decisions referenced:** [ADRs 0001–0008](decisions/README.md)

## 1. Problem

Job seekers practise interviews alone, with no feedback, or pay for coaching. Generic question lists ignore the candidate's CV and the specific job, and "AI interview" tools often hand back one opaque score with no explanation of where it came from.

**Intervo** is a text-based mock-interview practice platform. It tailors questions to the candidate's CV and the target job, evaluates each answer with **transparent, separately labelled techniques**, and tracks progress over time.

> Intervo is a **practice and learning tool**. It does not predict hiring outcomes and is not an assessment for employers.

## 2. Target users

| User | Need |
|---|---|
| Students and recent graduates | First interviews; learning what a good answer looks like |
| Job seekers changing role | Practise against a specific job description |
| Professionals | Sharpen technical explanations and behavioural stories |
| **Secondary:** students reading the codebase | A real, documented example of full-stack + NLP + ML + GenAI engineering |

## 3. Main user journeys

1. **Sign up → profile.** Create an account (email + password) and fill in a minimal profile: display name, target role, seniority.
2. **CV.** Upload a PDF or DOCX, review the extracted skills, experience, education and projects, and correct anything that's wrong.
3. **Job.** Paste a job description *or* pick a predefined role. Review the extracted requirements and the CV ↔ job comparison ("covered", "not found in CV": never "missing skill").
4. **Configure.** Choose the interview type (technical / behavioural / mixed), number of questions (3–10), and seniority.
5. **Interview.** Answer questions one at a time. Progress is saved after each answer, a refresh resumes where you left off, and follow-ups appear when an answer needs more depth.
6. **Feedback.** Per question: layered results (metrics, NLP, ML prediction where applicable, template feedback), an improved example answer, and follow-up practice.
7. **Report.** Session summary, competency breakdown, job requirements addressed or not addressed, learning priorities, and the methodology and limitations.
8. **Progress.** Dashboard with session history and trends (comparable sessions only).

## 4. Functional requirements (MVP)

### 4.1 Accounts
- FR-1 Register, log in, log out, change password, delete account (deletion removes all of the user's data and files).
- FR-2 Every resource belongs to one user, and the server enforces access.

### 4.2 CV
- FR-3 Upload PDF or DOCX up to **5 MB** (configurable), validated by extension, MIME type and file signature.
- FR-4 Text is extracted safely (no macros, no execution). Scanned image-only PDFs are rejected with a clear message (no OCR in the MVP).
- FR-5 Extract skills (taxonomy match), job titles, education, projects and years of experience where they can be detected. The user can edit the result.
- FR-6 Replace the CV. Old interview sessions keep a snapshot of the profile they used.

### 4.3 Job description
- FR-7 Paste text (≤ 20,000 characters) or choose a predefined role.
- FR-8 Extract required and preferred skills, technologies, responsibilities, seniority signals and assessable competencies.
- FR-9 Show the CV ↔ job comparison as "found in CV" or "not found in CV". Wording never implies the candidate lacks a skill.

### 4.4 Interview
- FR-10 Configure type, length and seniority.
- FR-11 Questions come from the curated bank (ADR-0007), ranked by job and CV relevance, plus CV-personalised experience questions. Repeats from recent sessions are avoided.
- FR-12 Session states: `draft → in_progress → completed`, and `in_progress → abandoned`. Invalid transitions are rejected by the API.
- FR-13 Answer length is 1–5,000 characters. Duplicate submissions are idempotent (the client sends an idempotency key).
- FR-14 Refreshing resumes the session on the next unanswered question.
- FR-15 At most one rule-based follow-up per question, triggered by low rubric coverage.

### 4.5 Evaluation and feedback
- FR-16 Every answer is evaluated through the four-layer contract (ADR-0008).
- FR-17 ML prediction only for technical questions with a curated reference answer. Otherwise the UI says why there's none.
- FR-18 Feedback includes: assessment, strengths, improvements, relevance, rubric coverage, missing details, an improved example answer and follow-up practice. STAR guidance applies to behavioural questions only.
- FR-19 Every displayed value shows its layer label and has an explanation tooltip.

### 4.6 Reports and dashboard
- FR-20 The session report is persisted and can be retrieved at any time later.
- FR-21 The dashboard shows real stored history only. Trends connect only sessions with the same `methodology_version`.
- FR-22 Any seeded demo data is created only by an explicit command and labelled "Demo data" in the UI.

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 Portability | `docker compose up --build -d` on a machine with only Docker installed (x86-64 and ARM64 targeted; verified architectures listed in `DEPLOYMENT.md`). |
| NFR-2 Offline | With the mock LLM, the running app needs no internet access. |
| NFR-3 Performance | Answer evaluation returns in < 3 s at p95 on a 4-core CPU. |
| NFR-4 Resources | Full stack runs with ≤ 4 GB RAM. No GPU. |
| NFR-5 Security | OWASP basics: argon2id, session cookies, CSRF header, rate limits, upload validation, no secrets in images or logs. |
| NFR-6 Privacy | Minimal personal data. No CV or answer text in logs. Account deletion removes files and rows. |
| NFR-7 Accessibility | WCAG 2.2 AA target: keyboard navigation, visible focus, contrast, labelled forms. |
| NFR-8 Reproducibility | ML training can be reproduced from scripts plus a fixed seed. Metrics in the docs come from `metrics.json`. |
| NFR-9 Testability | The automated test suite needs no paid API and no internet (apart from the separate ML data download). |
| NFR-10 Explainability | No unexplained blended score. Every number traces back to a documented formula or model. |

## 6. MVP scope

**In scope:** everything in §4, the curated question bank for the roles below, the ML pipeline and model (ADR-0003), the mock LLM, Docker deployment, the full documentation set and tutorials.

**Predefined roles (MVP):** Software Engineer (backend), Software Engineer (frontend), Data Analyst, Data Scientist / ML Engineer, Product Manager, General / Graduate.

## 7. Out of scope (MVP)

- A real LLM provider. **Deferred by the owner; to be raised at the end of the project** (ADR-0002).
- Voice or video interviews, speech analysis, facial analysis.
- Any hiring-probability, personality, honesty or intelligence inference.
- Password reset by email (needs an email service).
- OCR for scanned CVs.
- Languages other than English.
- Payments, organisations, or recruiter-facing features.
- The consented expert-rating and data-collection feature (planned after the MVP; ADR-0003).

## 8. Acceptance criteria (release)

1. A new user can register, upload a CV, add a job, complete a 5-question interview, see feedback, and reopen the report after logging out and back in.
2. The dashboard shows that session, and a second session appears as a trend point.
3. The technical-question feedback shows an ML prediction with the model version, **or** the labelled heuristic fallback, and never an unlabelled score.
4. `docker compose down` followed by `up` preserves all user data (volume test).
5. A fresh clone on a second machine starts with the documented steps only.
6. The ML metrics in `ML_METHODOLOGY.md` match `metrics.json` produced by the training script.
7. The automated tests pass with no network access to LLM providers.

## 9. Constraints and assumptions

- **No real LLM** in the MVP, so generated text comes from templates over measured results.
- ML training data is academic short-answer data (CC BY-SA 3.0; GPL for the evaluation-only set). **Commercial use requires legal review of the dataset licences.**
- English only. The ML model's behaviour on non-native or informal English is unmeasured.
- Single backend replica (in-process rate limiter).
- The skills taxonomy is curated in-repo for the MVP. A public taxonomy (e.g. O*NET or ESCO) may be evaluated later.

## 10. Release status (Phase 8, 2026-10-16)

Measured against the actual build. Evidence for each line is in [RELEASE_READINESS.md](RELEASE_READINESS.md).

| Criterion | Status | Evidence |
|---|---|---|
| AC-1 Full journey, report reopened after logging back in | ✅ Met | Playwright `full-journey` test, passed in a fresh clone |
| AC-2 Dashboard shows the session; a second session is a trend point | ✅ Met | `test_progress.py`; manual check on `/progress` |
| AC-3 ML prediction with model version, or labelled fallback | ✅ Met | Report shows `20261016-random_forest`; with the model removed it shows `heuristic-v1` ("Heuristic estimate") |
| AC-4 `down` then `up` keeps all data | ✅ Met | Phase 8: containers recreated, frozen report byte-identical |
| AC-5 Fresh clone on a second machine starts with the documented steps | ⚠️ Partly | A fresh clone with no cache and empty volumes, on the same Windows machine, starts with the documented steps **after two fixes this run uncovered**. No second physical machine was available. |
| AC-6 ML metrics in the docs match `metrics.json` | ✅ Met | Re-checked in the Phase 8 docs audit |
| AC-7 Tests pass without LLM network access | ✅ Met | Only the mock provider exists; 225 backend, 21 frontend, 2 e2e tests pass |

| Requirement | Status |
|---|---|
| FR-1 to FR-21 | ✅ Implemented. FR-22 doesn't apply: there is no demo data. |
| NFR-1 Portability | ⚠️ x86-64 verified; ARM64 not tested |
| NFR-3 Performance | ⚠️ p95 0.64 s measured on a 32-core host; a 4-core host wasn't available |
| NFR-4 Resources | ✅ ≈ 0.6–0.85 GB RAM measured, CPU only |
| NFR-7 Accessibility | ✅ axe-core: 0 WCAG 2.2 AA violations on the main pages (automated checks only; no screen-reader user testing) |
| Everything else | ✅ Met, see [TESTING_GUIDE](TESTING_GUIDE.md) and [SECURITY_AND_PRIVACY](SECURITY_AND_PRIVACY.md) |
