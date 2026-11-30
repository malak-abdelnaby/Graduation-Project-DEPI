# Troubleshooting

Every problem below was **actually seen and its fix verified** while building Intervo, unless marked *not reproduced*. Each entry gives the symptom, the cause, and the fix.

> First steps for any problem: `docker compose ps` (is everything `healthy`?), then `docker compose logs --tail 50 backend`. Error responses include a `request_id`: search the logs for it.

## Starting up

### "failed to connect to the docker API … dockerDesktopLinuxEngine"
**Cause:** Docker Desktop isn't running.
**Fix:** Start Docker Desktop and wait until it says it's running, then retry. *(Verified on Windows 11.)*

### "required variable POSTGRES_PASSWORD is missing a value"
**Cause:** there's no `.env` file, or `POSTGRES_PASSWORD` in it is empty.
**Fix:** run `cp .env.example .env` and set a long random value. *(Verified: the exact message is `Set POSTGRES_PASSWORD in .env (see .env.example)`.)*

### "Bind for 0.0.0.0:3000 failed: port is already allocated"
**Cause:** something else, often another container, is using port 3000.
**Fix:** set `FRONTEND_PORT=3001` in `.env`, run `docker compose up -d`, and open http://localhost:3001. *(Verified.)*

### Backend stays "unhealthy" after you changed `POSTGRES_PASSWORD`
**Cause:** PostgreSQL stores the password when the data volume is first created, so the new value in `.env` doesn't match. *(Not reproduced; follows from how the official PostgreSQL image works.)*
**Fix:** change it inside the database (`ALTER USER intervo PASSWORD '…';` via `docker compose exec db psql -U intervo`) before editing `.env`, or reset the data with `docker compose down -v` if it's disposable.

### Backend restarts in a loop: `FileNotFoundError: … /app/app/jobs/data/roles.yaml`
**Cause:** the file wasn't in your copy of the repository. Until Phase 8, the line `data/` in `.gitignore` matched *every* folder named `data`, so `backend/app/jobs/data/roles.yaml` and `backend/app/nlp/data/skills.yaml` were never committed. It only showed up in a fresh clone; the original working folder still had the files. *(Seen and fixed in the Phase 8 clean-environment run.)*
**Fix:** update to a version where `.gitignore` uses `/data/` (root only) and both YAML files are tracked: `git ls-files backend/app/jobs/data backend/app/nlp/data` should list them. To catch this kind of problem early, list ignored files under the source folders, skipping Python's `__pycache__`. This must print nothing:

```bash
git ls-files --others --ignored --exclude-standard backend/app frontend/src | grep -v __pycache__
```

## Using the app

### "The server is not reachable right now" (HTTP 502 `backend_unavailable`)
**Cause:** the frontend can't reach the backend (stopped or restarting).
**Fix:** `docker compose ps`, then `docker compose up -d --wait`. *(Verified by stopping the backend.)*

### "The service is temporarily unavailable" (HTTP 503 `database_unavailable`)
**Cause:** the database is down or restarting. Readiness also reports `"database": "unavailable"`.
**Fix:** `docker compose up -d db`. The backend reconnects on its own, with no restart needed. *(Verified.)*

### CV upload errors

| Message / code | Cause | Fix *(all verified by tests)* |
|---|---|---|
| `cv_no_text` "…may be a scanned image" | an image-only PDF | export a PDF with selectable text, or upload the .docx |
| `unsupported_file_type` | not a PDF or .docx (e.g. old .doc) | save as PDF or .docx |
| `file_too_large` | over 5 MB | compress images or export a smaller PDF |
| `cv_unreadable` | damaged, password-protected, or over 20 pages | re-export the file without a password |
| `invalid_file` | the content doesn't match the extension | upload the real file |

### Logged out immediately / can't stay logged in over plain HTTP
**Cause:** with `APP_ENV=production` (or `COOKIE_SECURE=true`), the session cookie is HTTPS-only, and browsers won't send it over plain `http://` (except sometimes to `localhost`). *(Not reproduced in the browser; this is browser behaviour by design.)*
**Fix:** use HTTPS in production, or `APP_ENV=development` locally. The e2e test container needs development mode for the same reason.

### Health shows `"ml_model": {"status": "fallback"}`
**Cause:** the trained model couldn't be loaded. Examples: `MODEL_VERSION` names a folder that doesn't exist, the features changed without retraining, or the scikit-learn version changed. Answers are then scored with the labelled heuristic.
**Fix:** `docker compose logs backend | grep "could not be loaded"` shows the reason. Clear or correct `MODEL_VERSION` in `.env`, or retrain ([Tutorial 06](tutorials/06-training-and-evaluating-a-model.md)), then `docker compose up -d`. *(Verified with `MODEL_VERSION=does-not-exist`.)*

## Machine learning

### "CERTIFICATE_VERIFY_FAILED" when downloading the Mohler dataset
**Cause:** that university server sends an incomplete certificate chain. Browsers fix this automatically; Python doesn't.
**Fix:** download the file in your browser from the URL the script prints, and save it as `backend/ml/data/raw/ShortAnswerGrading_v2.0.zip`. Its checksum is still verified. Never turn certificate checking off. *(Verified.)*

### Training stops with "database_url Field required"
**Cause:** an older `docker-compose.yml` without the placeholder `DATABASE_URL` for the `ml` service.
**Fix:** update the compose file (the `ml` service sets `DATABASE_URL: postgresql+psycopg://not-used@localhost/not-used`). *(Verified.)*

## Development on Windows

### Files created by a `docker run -v ./backend:/app …` command don't appear on your disk (Git Bash)
**Cause:** Git Bash rewrites paths that start with `/`, so `/app` became a Windows path and the container wrote somewhere else.
**Fix:** put `MSYS_NO_PATHCONV=1` before the command, e.g. `MSYS_NO_PATHCONV=1 docker compose run --rm -v ./backend:/app …`. *(Verified.)*

## Dependencies

### `npm install` fails with ERESOLVE about `@types/node`
**Cause:** Vitest needs Node types ≥ 22, and the project template had version 20.
**Fix:** the project pins `@types/node@22`. Run `npm ci` (which uses the lock file), not `npm install` with new packages. *(Verified.)*

### `pip install` fails with ResolutionImpossible (huggingface-hub)
**Cause:** sentence-transformers 6.1 needs `huggingface-hub` below 2.0.
**Fix:** keep the pinned `huggingface-hub==1.33.0` in `requirements.txt`. *(Verified.)*

## Tests

### `npm run typecheck` fails in a fresh clone: "Cannot find name 'LayoutProps'"
**Cause:** `LayoutProps` and `PageProps` are global types that Next.js **generates** (into the git-ignored `.next/` folder) during `next dev`, `next build` or `next typegen`. A folder where the app was never built doesn't have them. *(Seen in the Phase 8 clean-environment run.)*
**Fix:** the `typecheck` script now runs `next typegen && tsc --noEmit`. Use `npm run typecheck`, not a bare `npx tsc --noEmit`. *(Verified in a fresh clone.)*

### Frontend tests fail with timeouts, but pass when rerun
**Cause:** the machine was busy (for example during a Docker build), and UI tests exceeded the timeout.
**Fix:** the timeout is now 15 s. If it happens again, rerun when the machine is idle. *(Verified.)*

### Backend test results don't reflect your code change
**Cause:** the `backend-test` image contains a copy of the code from when it was built.
**Fix:** add `--build`, or mount your code: `docker compose --profile test run --rm -v ./backend:/app backend-test pytest` (with `MSYS_NO_PATHCONV=1` on Git Bash). *(Verified.)*

## Platform v2: AI, voice and jobs

### The header says "Rule-based" although Ollama is running
**Cause:** the backend can't reach Ollama, or `LLM_PROVIDER` isn't `ollama` in the backend container. Compose only passes variables listed in `docker-compose.yml`, and a value set in your shell only applies to that `docker compose up`.
**Fix:** set `LLM_PROVIDER=ollama` in `.env` and run `docker compose up -d`. Check with `curl http://localhost:11434/api/tags` on the host, and `GET /api/capabilities` should show `"provider": "ollama:qwen3.5:4b"`. The backend reaches the host through `host.docker.internal` (`extra_hosts: host-gateway`); with the `ollama` Compose profile, use `OLLAMA_BASE_URL=http://ollama:11434`. *(Verified.)*

### A report stays on "Preparing your report" for a few minutes
**Cause:** with a local model, each answer needs two model calls (feedback and the AI rubric). Measured on an RTX 4060 with `qwen3.5:4b`: about 2 minutes for 6 answers. The report endpoint returns `202` with progress until it's ready.
**Fix:** nothing to fix; the page polls by itself. Without a GPU, use a smaller model or `LLM_PROVIDER=mock`. *(Verified.)*

### Voice answers fail with "We couldn't read this recording" (`422 audio_unreadable`)
**Cause (seen during v2):** the audio decoder runs in a child process with a memory cap. Importing the whole speech stack in that child overran the cap, so every recording failed. Fixed by decoding with PyAV only and setting the cap relative to what the child inherits.
**Fix:** rebuild the backend image (`docker compose up -d --build backend`). If a single file still fails, check it's a real recording under 12 MB and 5 minutes; `test_real_audio_is_decoded_in_the_sandbox` covers a real WAV. *(Verified with a WAV through the live stack: transcribed in 3.8 s.)*

### The browser never asks for the microphone
**Cause:** browsers only allow the microphone on `https://` or `http://localhost`, and only when the page's `Permissions-Policy` allows it (`microphone=(self)`, set in `next.config.ts`). Opening the app by LAN IP over plain HTTP blocks it.
**Fix:** use `http://localhost:3000` locally, or HTTPS behind a reverse proxy ([DEPLOYMENT §5](DEPLOYMENT.md#5-serving-on-a-real-server-https)). You can always type instead. *(Verified: the e2e test checks the header.)*

### Opportunities is empty
**Cause:** the profile has no target role, skills or past titles yet (nothing to search for), job fetching is off (`JOB_FETCH_ENABLED=false`), or the machine has no internet access.
**Fix:** add a target role on the Profile page, then press **Refresh** on Opportunities (at most 6 times an hour). The **Job sources** panel shows each provider's last status and count. *(Verified.)*

### The first Opportunities page load is slow
**Cause:** the multilingual embedding model loads on first use (~15 s seen before v2's start-up warm-up was added).
**Fix:** the backend now warms it in the background at start-up; wait until `docker compose ps` shows the backend healthy and give it a few more seconds. *(Verified.)*

## Still stuck?

[Tutorial 09](tutorials/09-debugging-common-issues.md) shows a step-by-step debugging method. Include the `request_id` and the relevant log lines when asking for help.
