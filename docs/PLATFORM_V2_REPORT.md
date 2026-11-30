# Platform v2: Final Report

- **Date:** 2026-11-23
- **Scope:** the 13-phase brief to turn Intervo into an AI interview and career-development ecosystem. The starting point is in [PLATFORM_V2_ASSESSMENT.md](PLATFORM_V2_ASSESSMENT.md), decisions in ADRs [0009](decisions/0009-local-llm-ollama.md)–[0013](decisions/0013-job-recommendations.md), and the task tracker in [IMPLEMENTATION_PLAN.md § Platform v2](IMPLEMENTATION_PLAN.md#platform-v2).
- **Committed, not deployed.** The work was committed at the owner's request as `bc1ea98` on `main` (not pushed). Nothing was deployed, and no paid service, API key or purchase was used.

## 1. What was built

| Phase | Result |
|---|---|
| V1 Audit | Feature inventory, security and performance assessment, MarkeTrax design-language extraction ([assessment](PLATFORM_V2_ASSESSMENT.md)) |
| V2 Design system | MarkeTrax-inspired OKLCH tokens (light and dark), IBM Plex Sans / Plex Sans Arabic / Plex Mono + Source Serif 4 (self-hosted), a split UI kit (`components/ui/`), a top navigation bar, a new logo (in a separate session) |
| V3 Career profile + CV | CV parser `cv-rules-2` (Arabic headings), optional background AI extraction (experience, languages, summary), career preferences, a profile completeness score, CV files no longer kept by default |
| V4 Multilingual | Typed client i18n (English, Arabic with RTL); interviews, the assistant and speech in English, Modern Standard Arabic or Egyptian Arabic; 108 of 108 bank questions translated into Arabic (machine translation, labelled unreviewed) |
| V5 Live voice interview | Conversation engine (intro, acknowledgements, AI or rubric follow-ups, closing, time-boxed and early finish), faster-whisper transcription with a sandboxed decoder, an editable transcript, browser text-to-speech (Piper optional), audio observations (pace, fillers, pauses; never personality or emotion) |
| V6 Advanced evaluation | Layer 5 AI rubric: 9 dimensions with 1–5 anchors and verified evidence quotes, 0–100 rounded to 5, a readiness level, skill gaps and curated free resources; background evaluation and report building (`202` while processing) |
| V7 Jobs + applications | 7 keyless public providers (+ Adzuna and Jooble with free keys, Remotive opt-in, no LinkedIn), HTML sanitising, cross-provider de-duplication, an explainable 8-component ranking with relevance and role gates, application tracking, "Prepare" to start a tailored interview |
| V8 Roadmap | Readiness from evidence (profile, reports, gaps), milestones with dependencies, curated resources and exercises, progress tracking, refresh that keeps progress |
| V9 Career companion | Grounded in the user's own data, English, Arabic or Egyptian Arabic, text or voice, allow-listed actions validated on the server |
| V10 Avatar | A lightweight SVG interviewer avatar with speaking and listening states (respects reduced motion) |
| V11 Dashboard | One aggregated call: profile, interviews, trends, roadmap readiness, top matches, applications and translated insights |
| V12 Security + performance | See §3 |
| V13 Validation + docs | See §2 and §4 |

API: 28 → **56 endpoints**; database: 10 → **17 tables** (migration `0004`, reversible).

## 2. How it was verified

| Check | Result |
|---|---|
| Backend tests (pytest, real PostgreSQL) | **295 passed**, ruff, ruff format and mypy (119 files) clean |
| Frontend | **33 Vitest tests** passed; ESLint and `tsc` clean; `next build` passes (21 routes, partial prerendering) |
| End-to-end (Playwright, mock mode) | **2 passed** in 17 s (journey 14.9 s), see §2a |
| Dependency audit | `npm audit --omit=dev`: 0 vulnerabilities (frontend and e2e). `pip-audit`: pypdf 6.21.0 had 11 advisories → **upgraded to 6.21.4**, no others found. PyTorch `+cpu` can't be audited automatically. |
| Live smoke test with Ollama (`qwen3.5:4b`, RTX 4060 8 GB) | the full API journey through the frontend proxy, see below |

**Live smoke test** (real stack, real models, scripted through `http://localhost:3000/api`):

| Step | Measured |
|---|---|
| CV upload → AI extraction finished in the background | upload 1.2 s; extraction completed (`ai+rules`) |
| Voice answer: real WAV → transcript | **3.8 s**, accurate transcript; pace 144 wpm, 1 filler detected |
| Interviewer turns (acknowledgement + AI follow-up) | 1.3–2.7 s per answer |
| Report for 6 answers (feedback + AI rubric per answer) | ready after ~2 minutes in the background; AI scores with quoted evidence |
| Job sources | all 7 keyless providers OK (300 / 58 / 137 / 171 / 1,991 / 399 / 869 listings); 864 matches for a backend profile |
| Assistant in Egyptian Arabic | 5.4 s, grounded in the report's real gaps, 3 valid actions |
| Roadmap (AI wording) / dashboard | 9.4 s / 1.2 s (before the listing-load fix below) |
| Arabic interview | curated Arabic questions, Arabic interviewer turns, Arabic report summary |

### 2a. End-to-end

`full-journey`: register → upload CV → review skills → career preferences → predefined job → technical text interview to completion → report with every layer labelled → progress → roadmap generate → opportunities → assistant → Arabic RTL switch → log out and back in → delete account. Plus `pages send security headers` (including `microphone=(self)`).

## 3. Problems found and fixed during validation

| Problem | Fix |
|---|---|
| Every voice recording returned `422` in the live stack: importing the speech stack in the decode child overran its 1 GB memory cap | Decode with PyAV only; cap = inherited address space + 768 MB; regression test with a real WAV |
| `AUDIO_RETENTION_HOURS` was documented but had no behaviour (audio is never stored) | Removed from config, Compose, `.env.example` and the ADR; capabilities report `audio_stored: false` |
| A "Developer Relations" posting scored 80 for a backend profile | Role gate; generic job words ignored in title similarity; whole-phrase title containment only for distinctive titles (a past title "Junior Developer" no longer matches "Developer Relations"); regression tests |
| The AI assessor called Egyptian Arabic "unprofessional", scored 1/5 everywhere, and its MSA-rewritten quotes failed verification | Assessor instructions: never penalise dialect, register, accent or code-switching; quotes must stay in the candidate's own words. Re-tested 3×: 9/9 scores kept, fairer scores |
| First recommendations request took ~15 s (lazy model load) | Multilingual encoder warmed in the background at start-up |
| pypdf security advisories | 6.21.0 → 6.21.4 |
| Recommendations and dashboard loaded every listing's full description (~1.2 s for ~4,000 rows) | Descriptions deferred and loaded only for the shown page or a text search; duplicates ranked by `octet_length`: ~0.2 s |
| e2e locators: "Your answer" also matched the new answer-mode radios; the header language picker never resolved by label | exact label match; role-based locator for the language picker |
| Typo in one Arabic question | corrected |

## 4. Documentation updated

API_GUIDE (all 56 endpoints), DATABASE_DESIGN (v2 tables and columns, retention), ARCHITECTURE (v2 modules, flows, rate limits, Docker), LLM_INTEGRATION_GUIDE (rewritten for Ollama and AI tasks), SECURITY_AND_PRIVACY (voice, prompt injection, outbound calls, retention), TESTING_GUIDE, TROUBLESHOOTING (v2 issues actually seen), README and docs index, `.env.example`, ADRs 0009–0013, and the new [LICENSING.md](LICENSING.md).

## 5. Known limitations

- **AI score variance.** A 4B local model gives somewhat different rubric scores on repeated runs (seen: one run of three scored a point lower across the board). Scores are labelled as AI estimates, always shown with quotes, and never blended into the measured layers.
- **Arabic evaluation is partial.** Rubrics, reference answers and keyword coverage are English; Arabic answers rely on multilingual similarity and the AI rubric. The Arabic question texts are machine-translated and unreviewed.
- **Voice in the browser** was verified through the API with a real recording and through the e2e header check, but a microphone recording in a real browser wasn't automated.
- **Job coverage** is what free public APIs offer (mostly remote and tech roles). Ranking scores every cached listing per request (~4,000 now: ~0.2 s to load without descriptions, ~0.2 s to rank); pgvector or caching would be the next step past ~20,000.
- **Rate limits and background jobs are in-process**, so a single backend instance is assumed (unchanged from release 1).

## 6. Decisions for the owner

1. **Code licence** (still open from release 1): MIT or Apache-2.0 would match the dependencies ([LICENSING §7](LICENSING.md#7-before-publishing-intervo)).
2. **Arabic review:** have a native speaker review `backend/app/questions/i18n/ar.yaml` before relying on it.
3. **Optional job keys:** free Adzuna/Jooble developer keys add non-remote, country-specific listings. Check which countries each covers for your audience before signing up.
4. **Hosting and CI:** the work is committed locally (`bc1ea98`) but not pushed; there is no shared remote or CI yet.
5. The stray empty `backend;C` directory at the repository root can be deleted.
