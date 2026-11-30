# Platform v2: Assessment and Architecture

- **Date:** 2026-11-22
- **Scope:** evolve Intervo from a text mock-interview tool into a multilingual AI interview and career-development platform (career profile, voice interviews, advanced evaluation, job recommendations, roadmaps, career companion, unified dashboard), restyled in the MarkeTrax design language.
- **Status of the work:** tracked in [IMPLEMENTATION_PLAN.md § Platform v2](IMPLEMENTATION_PLAN.md#platform-v2).

This document is the Phase-1 deliverable: what exists, what is wrong or missing, and how v2 is built on top of it without replacing working parts.

---

## 1. Architecture overview (as found)

Intervo is a **modular monolith** ([ADR-0001](decisions/0001-modular-monolith.md)) in three containers:

| Service | Technology | Notes |
|---|---|---|
| `frontend` | Next.js 16 (App Router, `cacheComponents`), React 19, TypeScript, Tailwind 4 | Proxies `/api/*` to the backend (one origin, first-party cookie, backend never exposed) |
| `backend` | FastAPI, Pydantic v2, SQLAlchemy 2 (sync), Alembic | One module per domain: `router → service → models`, imports only go downward |
| `db` | PostgreSQL 17.6 | JSONB for extracted/snapshotted data |

Everything runs offline after the image build: spaCy tokenizer, local `all-MiniLM-L6-v2` embeddings (CPU), and a trained scikit-learn random-forest answer-correctness model are baked into the backend image.

## 2. Existing feature inventory (all must keep working)

| Area | What exists | Where |
|---|---|---|
| Accounts | Register, login, logout, change password, delete account (argon2id, DB sessions, HttpOnly cookie, CSRF header) | `backend/app/auth` |
| Profile | Display name, target role, seniority | `backend/app/profiles` |
| CV | PDF/DOCX upload with magic-byte checks, zip-bomb guard, sandboxed child-process parsing (15 s / 768 MB), rule-based extraction (skills via a 137-skill taxonomy, titles, education, projects, years), user review | `backend/app/cv` |
| Job targets | 6 predefined roles or pasted job descriptions, rule-based analysis, CV comparison | `backend/app/jobs` |
| Question bank | 98 curated questions with rubrics and reference answers, validated YAML | `backend/app/questions` |
| Interviews | Explainable question selection, CV-personalised templates, rule-based follow-ups, state machine, idempotent answers with row locks, resume, 7-day expiry | `backend/app/interviews` |
| Evaluation | Four separately-labelled layers: measured metrics, NLP, ML estimate, template feedback ([ADR-0008](decisions/0008-scoring-contract.md)) | `backend/app/evaluation`, `backend/app/ml`, `backend/app/llm` |
| Reports / progress | Frozen per-interview reports, like-for-like progress trends | `backend/app/reports` |
| Frontend | 13 pages, small Tailwind component kit, hand-written SVG trend chart | `frontend/src` |
| Tests | ≈225 backend tests (real PostgreSQL), 15+ Vitest tests, one Playwright journey | `backend/tests`, `frontend/src/**/__tests__`, `e2e/` |

Baseline verified on 2026-11-22: the full backend suite passes in Docker.

## 3. Technology stack

Unchanged foundations: Next.js 16 / React 19 / TypeScript / Tailwind 4; FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 17; Docker Compose. v2 adds only what a feature needs (§10, §11).

## 4. Database overview

Ten tables (`users`, `auth_sessions`, `candidate_profiles`, `cv_documents`, `job_targets`, `interview_sessions`, `session_questions`, `answers`, `evaluations`, `session_reports`), described in [DATABASE_DESIGN.md](DATABASE_DESIGN.md). Good practices already in place: naming conventions for constraints, check constraints for enums, per-user filtering in every query, snapshots so old reports stay interpretable, cascade deletes from `users`.

## 5. AI integration overview

- `LLMProvider` protocol with a timeout/validation/retry wrapper, and only a **mock** provider (templates). Output schemas are text-only by design (no model may invent a score).
- Embeddings: English-only MiniLM. ML model: trained on English school-science short answers.
- No speech, no generation of questions, no conversational behaviour, no multilingual support.

## 6. Existing design system

A small indigo/grey Tailwind kit (`components/ui.tsx`: Button, TextField, TextArea, Alert, Card, Badge, PageHeader, EmptyState, Spinner) with system fonts and automatic dark mode. Accessible (labels, focus rings, `aria-*`), but visually generic and with no shared layout primitives (metric strips, tables, sections).

### MarkeTrax reference (extracted from `crawling/apps/web` and `data-mesh-platform/frontend`)

Both repositories share one token set (data-mesh carries the more complete version, with a dark theme and a contrast fix for `--muted-foreground`):

| Aspect | MarkeTrax convention |
|---|---|
| Colour | OKLCH tokens: warm off-white background `oklch(0.9745 0.0041 121.56)`, deep green-black foreground, **burnt-orange primary** `oklch(0.5828 0.1624 40.77)`, green-tinted muted/accent surfaces, blue `info`/`ring`, semantic success/warning/destructive each with a `-soft` surface; full dark theme |
| Type | IBM Plex Sans (UI), IBM Plex Mono (eyebrows, numbers, badges, IDs), Source Serif 4 (page and section titles) |
| Page anatomy | Mono uppercase eyebrow in primary → serif H1 → bottom border; sections with a 4 px `info` left rule; content inside a white "workspace" surface with a large soft shadow |
| Background | Subtle 48 px vertical grid lines on the page background |
| Radius / shadow | 0.5 rem base (sm/md/lg/xl scale), `shadow-xs/sm/md/workspace` |
| Navigation | Top bar (brand tile with mono initials, text nav with active underline/soft-primary pill, status badge, session action); second row on mobile |
| Components | Metric strip (mono uppercase labels, tabular numbers), dense striped tables with sticky headers and primary-soft hover, soft-tinted alerts with icons, mono uppercase badges, dashed empty states with serif titles, Lucide icons |
| Motion | Colour transitions only; `prefers-reduced-motion` respected |

Application-specific features of those repositories (crawler runs, data contracts, mapping trees) are **not** relevant and are not copied.

## 7. Security assessment

Strong baseline: argon2id; hashed session tokens; CSRF custom header + SameSite=Lax; per-user filtering returning 404 on foreign IDs; magic-byte file checks; sandboxed parsing; body-size limit; strict CSP and security headers; JSON logs that exclude personal data; server-made storage paths.

Findings to address in v2:

| # | Finding | Severity | Plan |
|---|---|---|---|
| S1 | Uploaded CV files are kept on disk indefinitely although they are never read again after parsing | Medium (privacy) | Delete the file after successful extraction by default (`CV_KEEP_FILE=false`) |
| S2 | No defences yet against prompt injection (irrelevant with the mock, essential with a real model) | High once an LLM is enabled | Untrusted-content fencing, instruction hierarchy, schema-constrained output, evidence verification, no free-form tool execution |
| S3 | `Permissions-Policy: microphone=()` blocks voice features | Blocker for voice | Allow `microphone=(self)` only |
| S4 | New outbound HTTP (job APIs, Ollama) introduces SSRF risk | High if done naively | Fixed provider hosts; board/company identifiers validated by regex; URLs built server-side; no user-supplied URLs fetched |
| S5 | In-memory rate limiter is per process | Low (single container by design) | Unchanged; documented |

## 8. Performance assessment

- Answer evaluation is synchronous (≈0.5 s, fine). An LLM evaluation layer (5–15 s) must **not** block the interview turn → background processing.
- Report generation is synchronous on first request → must become a background job once LLM layers exist (the Next.js proxy times out at 30 s).
- Local LLM latency measured on the target machine (RTX 4060 Laptop, 8 GB): `qwen3.5:4b` ≈ 4 s for a structured interviewer turn when warm, ≈ 2 min on a cold first load → warm-up at start-up and timeouts with rule-based fallbacks.
- Frontend: no code splitting concerns today; charts are hand-rolled SVG (kept: no chart library needed).

## 9. Technical debt

- Stray empty directory `backend;C` at the repository root (a mistyped path from an earlier session). Harmless; noted, not deleted without the owner's say.
- `frontend/src/components/ui.tsx` mixes all primitives in one file; v2 splits it into `components/ui/*`.
- Labels are hard-coded English strings across components (no i18n layer).
- ADR-0008 forbids any blended score; v2 needs AI rubric scores → amended by a new ADR rather than silently ignored.

## 10. Proposed architecture

The modular monolith stays. New capabilities are new backend modules and frontend routes; existing modules are extended in place.

```mermaid
flowchart LR
    B[Browser<br/>mic · speechSynthesis · avatar] -->|/api/*| F[Next.js]
    F --> A[FastAPI]
    A --> DB[(PostgreSQL)]
    A -->|HTTP JSON schema| OL[Ollama<br/>local LLM]
    A --> W[faster-whisper<br/>local STT]
    A -.optional.-> P[Piper TTS<br/>separate binary]
    A -->|fixed hosts, cached| J[Job APIs<br/>Arbeitnow · Himalayas · Jobicy · RemoteOK<br/>Greenhouse · Lever · Ashby · Adzuna* · Jooble*]
```

| Concern | Decision | Why |
|---|---|---|
| LLM | `OllamaProvider` beside the mock, chosen by `LLM_PROVIDER`; default model `qwen3.5:4b` (Apache-2.0), strong multilingual incl. Arabic, fits 8 GB VRAM; structured output via Ollama JSON-schema `format` | Open weights, local inference, no data leaves the machine, no cost ([ADR-0009](decisions/0009-local-llm-ollama.md)) |
| Generic AI tasks | `app/llm/tasks.py`: each task = input model, prompt, output model, rule-based fallback | Swap models without touching callers; every feature still works (labelled) without a model |
| Speech-to-text | `faster-whisper` (MIT), multilingual `small` model baked into the image; language hint + technical-vocabulary prompt for Arabic/English code-switching | Best open quality/latency trade-off on CPU; Egyptian Arabic is the weakest case and is documented ([ADR-0010](decisions/0010-speech-stack.md)) |
| Text-to-speech | Provider abstraction: `browser` (Web Speech API, OS voices, default) or `piper` (separate binary, GPL-3.0, invoked as a process) | No GPL code linked into the app; zero-install default |
| Realtime | Turn-based HTTP: record a turn in the browser → upload → transcribe → interviewer turn → speak | Works through the existing proxy and auth, robust reconnection, no WebSocket infrastructure; streaming is a documented future step |
| Multilingual | Client-side i18n (typed dictionaries, `lang`/`dir` set before paint), IBM Plex Sans Arabic, logical CSS properties; language passed to every AI task; multilingual embeddings `paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0) for cross-lingual relevance and job matching ([ADR-0011](decisions/0011-multilingual.md)) | No route restructuring; works with Cache Components |
| Evaluation | New **AI assessment** layer: anchored 1–5 rubric per dimension with **verbatim evidence quotes** (verified against the transcript), separate from measured, NLP and ML layers; audio observations as their own measured layer ([ADR-0012](decisions/0012-ai-rubric-assessment.md)) | Evidence-based scores without blending layers |
| Job recommendations | Provider interface + aggregator (concurrent fetch, per-provider cache/rate limit, normalisation, fingerprint dedupe, expiry) + hybrid explainable ranking (skills, title, semantic, seniority, experience, location/remote, interview performance) ([ADR-0013](decisions/0013-job-recommendations.md)) | Breadth from legitimate sources with explainable relevance |
| Vector search | In-process NumPy cosine over the cached pool (hundreds–low thousands of listings) | No database image change needed now; pgvector is the documented next step |
| Background work | In-process worker pool for AI evaluation, report building and job refresh; idempotent, safe to re-trigger | Single-container deployment; no broker needed |
| Assistant | Context retrieval by intent (minimal fields), JSON reply with **allow-listed actions** validated server-side and confirmed by the user in the UI | LLM never executes anything |
| Avatar | Lightweight SVG with idle/listening/thinking/speaking states, audio-reactive mouth via Web Audio | Cheap, accessible, no licence risk |
| UI | MarkeTrax tokens and patterns in `components/ui/*`, Lucide icons (ISC), Fontsource fonts (OFL) | Matches reference; self-hosted fonts keep the strict CSP |

## 11. Implementation roadmap

| Phase | Deliverable |
|---|---|
| 1 Audit | This document |
| 2 Architecture + design system | Tokens, fonts, UI kit, app shell, ADRs 0009–0013 |
| 3 Career profile + CV analysis | AI-assisted extraction with confidence/provenance, extended reviewable profile, preferences, file retention fix |
| 4 Multilingual foundation | i18n layer (en/ar), RTL, language preference, language-aware AI tasks |
| 5 Live voice interview | Interview config (type incl. HR, difficulty, duration, language, mode), conversation engine (intro, prefaces, LLM follow-ups, adaptive ordering, time management, closing), STT/TTS, live interview UI |
| 6 Advanced evaluation | AI rubric layer, audio metrics, background report jobs, richer reports, comparison with previous interviews |
| 7 Job recommendations | Providers, aggregation, dedupe, ranking, filters, pagination, application tracking |
| 8 Roadmap | Gap analysis, curated learning catalogue, milestones, adaptive refresh, progress |
| 9 Companion | Conversations, context retrieval, actions, voice |
| 10 Avatar | SVG avatar shared by interview and companion |
| 11 Dashboard | Unified career dashboard with grounded insights |
| 12 Optimisation + security | Review, dependency audit, hardening |
| 13 Validation | Tests, e2e journey, docs |

## 12. Risks and dependencies

| Risk | Impact | Mitigation |
|---|---|---|
| Local LLM unavailable or slow | Generated features degrade | Rule-based fallbacks everywhere, labelled; warm-up; bounded timeouts |
| Small-model output quality | Wrong extractions or judgements | Schema validation, evidence verification, user review of CV data, AI layer clearly labelled |
| Egyptian Arabic STT accuracy | Mis-transcribed answers | Editable transcript before submitting; larger model selectable by env; documented |
| Job API terms change | Provider breaks or becomes non-compliant | Per-provider enable flags, attribution, caching within published limits; Remotive opt-in only (its terms forbid showing jobs behind sign-ups) |
| LinkedIn | No authorised job-search API exists for this use | Not integrated; documented with alternatives |
| Image size | Backend image grows (Whisper + multilingual embeddings) | Pinned revisions baked once; documented sizes |
| Licensing | Piper is GPL-3.0; Qwen licence must be verified per release | Piper only as an external process (optional); licences documented in [LICENSING.md](LICENSING.md) |
