# Security and Privacy

Intervo handles CVs, interview answers and accounts, so it has to protect them. This document explains each protection in plain language, where it lives in the code, and how it's tested. Decisions: [ADR-0004](decisions/0004-auth-email-password-sessions.md) (authentication), [ADR-0006](decisions/0006-model-artifact-management.md) (model loading), [ADR-0008](decisions/0008-scoring-contract.md) (scoring), and for Platform v2 [ADR-0009](decisions/0009-local-llm-ollama.md) (local LLM), [ADR-0010](decisions/0010-speech-stack.md) (speech) and [ADR-0013](decisions/0013-job-recommendations.md) (job sources).

## 1. Accounts and authentication

| Protection | What it means | Code | Tested by |
|---|---|---|---|
| **argon2id password hashing** | Passwords are never stored, only a slow, salted hash. A stolen database doesn't reveal them. | `auth/security.py` | `test_password_is_stored_hashed` |
| **Server-side sessions** | The browser holds a random token in an `HttpOnly` cookie; the database stores only its SHA-256. Logout deletes the session. | `auth/service.py` | `test_session_token_is_stored_hashed`, `test_login_and_logout` |
| **Secure cookies** | `SameSite=Lax`, and `Secure` outside development | `core/config.py` | `test_cookies_are_secure_outside_development` |
| **Session expiry** | 7 days of inactivity (configurable). Expired sessions are rejected and cleaned up. | `auth/service.py` | `test_expired_sessions_are_rejected_and_cleaned_up` |
| **Password change ends other sessions** | A leaked password stops working everywhere else | `auth/service.py` | `test_change_password_logs_out_other_sessions` |
| **Rate limits** | 10 login attempts per email (and 100 per IP) per 5 minutes; per-user limits on uploads, interviews, answers, transcriptions (120/h), speech synthesis (300/h), job refreshes (6/h), roadmaps (20/h) and assistant messages (60/h) | `core/rate_limit.py` | `test_login_is_rate_limited` |
| **Generic login errors** | "Email or password is incorrect" either way, with similar timing | `auth/service.py`, `security.py` | `test_login_with_wrong_password_gives_generic_error` |

**Known trade-off:** registering with an email that's already used returns `409 email_taken`, which reveals that the email has an account. Many apps accept this for usability, and the registration rate limit slows mass probing.

## 2. Authorisation: you only see your own data

Every query for user data filters by the logged-in user's id in the **service layer**, never only in the UI. A resource that belongs to someone else returns `404`, exactly like one that doesn't exist, so IDs can't be probed. `test_every_resource_endpoint_hides_other_users_data` tries every ID-based endpoint as another user, and `test_protected_endpoints_require_login` checks that everything private needs a login.

## 3. Web protections

| Threat | Protection |
|---|---|
| **CSRF** (another site making your browser send requests) | State-changing requests need the `X-Requested-With: intervo` header, which a plain HTML form can't add, plus `SameSite=Lax` cookies (`core/middleware.py`) |
| **XSS** (injected scripts) | React escapes all text. No `dangerouslySetInnerHTML` anywhere. A **Content-Security-Policy** allows scripts only from Intervo itself. `HttpOnly` cookies can't be read by scripts. |
| **Clickjacking** | `X-Frame-Options: DENY` and `frame-ancestors 'none'` |
| **Content sniffing** | `X-Content-Type-Options: nosniff` |
| **Unneeded browser features** | `Permissions-Policy` turns off camera, geolocation and payment. The microphone is allowed **only for Intervo's own pages** (`microphone=(self)`) for voice interviews, and the browser still asks the user before recording. |
| **SQL injection** | All queries go through SQLAlchemy with bound parameters. No SQL is ever built from strings (checked in Phase 7). |
| **CORS** | Not opened: the browser talks to one origin, and Next.js proxies to the backend |
| **Huge requests** | Bodies over 6 MB are cut off while still arriving (`core/body_limit.py`) |

The security headers are checked by the e2e test `pages send security headers`. `'unsafe-inline'` is still allowed for scripts and styles because Next.js emits small inline snippets. Removing it would need per-request nonces, a possible future improvement.

## 4. Uploaded CVs

CVs are **untrusted input**:

1. The type is checked by **content** (magic bytes), not the file name. `.doc` and anything else is rejected.
2. Size is limited to **5 MB**, and Word archives that would unpack to more than 50 MB (zip bombs) are rejected.
3. Text is extracted in a **separate child process** with a 15-second limit and a 768 MB memory cap, so a malicious file can't hang or crash the server.
4. Encrypted PDFs, PDFs over 20 pages, and image-only PDFs get a clear message.
5. **By default the file is not kept** (v2): it is parsed and discarded, and only the structured fields are stored. With `CV_KEEP_FILE=true`, files are stored under a **server-generated name** (`cv/<user>/<random>.pdf`) with permissions `600`. The original name is only displayed, so path tricks like `../../etc/passwd` do nothing.
6. Nothing in a CV is ever executed or followed as an instruction. Only structured fields reach the rest of the app.

Tested in `test_cv.py` and `test_hardening.py::test_hostile_uploads_are_rejected_safely`, which covers nine hostile files: random bytes, encrypted, too many pages, truncated, zip bomb, renamed executable and more.

## 5. Prompt injection and generated text

With `LLM_PROVIDER=ollama`, a local model reads CVs, answers, transcripts, job descriptions, listings and chat messages, all treated as **untrusted** ([LLM_INTEGRATION_GUIDE §6](LLM_INTEGRATION_GUIDE.md#6-prompt-injection)):

- untrusted text is **fenced** in `<untrusted_data>` tags (fence-closing sequences and invisible/bidi control characters removed) and the system message says it is data;
- outputs must match a **JSON schema**, and no task can call tools or run anything;
- **evidence quotes are verified** against the answer, and AI scores without real quotes are dropped;
- the assistant can only **suggest** allow-listed actions, which the server validates against the user's own data and the user has to click;
- measured metrics, NLP features and the ML prediction are computed **before and without** the model, so injected text can't change them;
- job descriptions from providers are converted to plain text and rendered as text (never as HTML).

`looks_like_injection` only flags suspicious input in the logs; it never blocks, so honest candidates are never penalised by a false positive.

## 5a. Voice recordings

Recordings are **untrusted input** too. They are limited to 12 MB and 5 minutes, decoded **in memory** in a separate child process with a memory cap (what the child inherits + 768 MB) and a 20-second limit, so a malformed file can't hang or crash the server ([`speech/stt.py`](../backend/app/speech/stt.py), `test_real_audio_is_decoded_in_the_sandbox`). **Audio is never written to disk or stored**: only the transcript (which the user can correct before submitting) and numeric pace/filler/pause metrics are kept. Speech recognition runs locally (faster-whisper); nothing is sent to a cloud speech service.

## 6. Secrets and configuration

- Secrets: `POSTGRES_PASSWORD`, and optionally the job-source keys `ADZUNA_APP_ID`/`ADZUNA_APP_KEY` and `JOOBLE_API_KEY` (empty by default; those sources are simply skipped). All are kept in `.env` only, read by the backend, and never sent to the browser or written to logs. `.env` is git-ignored and excluded from images by `.dockerignore`, which Phase 7 confirmed by inspecting both images. The frontend has no secrets at all: every external call happens in the backend.
- No secret has a default value: Compose refuses to start without `POSTGRES_PASSWORD`.
- Containers run as **non-root** users. Backend code and models are **owned by root and read-only** for the app user, and only `/data/uploads` is writable.
- The database and backend aren't published on the host; only the frontend port is.

## 7. Logging

Logs are JSON, one line per request, with a request ID. They **never** contain passwords, session tokens, CV contents, answer text or email addresses. `test_logs_never_contain_passwords_tokens_or_answers` runs a full flow and searches every log record for those values. Unexpected errors are logged in full on the server, while the client sees only "Something went wrong" plus a request ID (`test_unexpected_errors_return_a_generic_message`).

## 8. Privacy and data retention

| Data | Kept | Deleted when |
|---|---|---|
| Account, profile | until account deletion | **Settings → Delete account**: everything below goes too |
| CV file | **not kept by default**; with `CV_KEEP_FILE=true`, until replaced or deleted | replacing or deleting the CV, or deleting the account |
| Voice recordings | **never stored** (decoded in memory, then discarded) | n/a |
| Transcripts and audio metrics | as the answer text and numbers, until account deletion | account deletion |
| Roadmaps, tracked applications, assistant conversations | until account deletion | account deletion; conversations can also be deleted individually |
| Job listings | shared cache of **public** postings, pruned after `JOB_LISTING_TTL_DAYS` (30) without being seen | not personal data |
| CV full text | **never stored**: only extracted fields | n/a |
| Jobs, interviews, answers, evaluations, reports | until account deletion | account deletion (database cascade + file removal) |
| Login sessions | until logout or 7 days idle | logout, expiry, password change (other sessions) |
| Backups | your responsibility | see [DEPLOYMENT](DEPLOYMENT.md#backup-and-restore). Backups contain personal data. |

**Minimal data:** no date of birth, gender, nationality, photo or address is collected. None of them could ever influence scoring.
**What leaves the machine:** the LLM (Ollama) and speech recognition run locally, so answers, CVs and recordings never leave it. The only outbound calls are to the **public job APIs** listed in [ADR-0013](decisions/0013-job-recommendations.md), which receive search keywords derived from your target roles (and, for some sources, a location) and a generic `User-Agent`: never your name, email, CV or answers. Set `JOB_FETCH_ENABLED=false` to turn them off completely. The interviewer's voice uses the browser's built-in speech synthesis, which on some systems uses an online voice provided by the browser or OS vendor; only the interviewer's question text goes through it, never your answers. Set `TTS_PROVIDER=piper` with an installed voice for fully local speech.

## 9. Fairness

Intervo doesn't infer personality, intelligence, honesty or hiring probability. Scoring uses only the answer text compared with curated rubrics and reference answers. Known language-style biases of the ML model (length, wording overlap) are documented in [ML_METHODOLOGY §6](ML_METHODOLOGY.md#6-limitations-and-potential-bias).

## 10. Known limitations and future work

- `X-Forwarded-For` is trusted for the per-IP limit. In production, a reverse proxy must overwrite it ([DEPLOYMENT §5](DEPLOYMENT.md#5-serving-on-a-real-server-https)).
- Rate-limit counters live in memory, so a single backend instance is assumed.
- No email verification or email-based password reset (no email service).
- The CSP still allows `'unsafe-inline'`.
- Docker base images are pinned by tag, not digest.
- Joblib model files can execute code when loaded. Only the repository's own artifacts are ever loaded.
- Model weights (embeddings, Whisper) are downloaded from Hugging Face at image build time and pinned by name (the embedding model by revision); Ollama models are pulled by the operator.
- Job listings come from third parties. Their text is sanitised and treated as untrusted, but a listing could still be misleading; Intervo always links to the original posting and never applies on the user's behalf.
- Arabic question translations are machine-generated and not yet reviewed by a native speaker.

## Reporting a problem

This is a learning project. If you find a security issue, describe it privately to the maintainers rather than in a public issue.
