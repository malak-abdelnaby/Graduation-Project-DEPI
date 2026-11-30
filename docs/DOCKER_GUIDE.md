# Docker Guide (using Intervo as the example)

This guide explains the Docker ideas you need to run, debug and change Intervo. Every command was run against this repository during Phase 2 (2026-10-16, Docker 29.4 on Windows 11 / WSL2).

## 1. Images vs. containers

- An **image** is a read-only package: an operating system layer, a language runtime, our code and its dependencies. It's built from a `Dockerfile`. Think of it as a *recipe that has already been cooked and frozen*.
- A **container** is a running instance of an image. You can delete a container and start a fresh one from the same image at any time.

Intervo builds two images of its own and uses one official image:

| Service | Image | Built from |
|---|---|---|
| `frontend` | `intervo-frontend:local` | [`frontend/Dockerfile`](../frontend/Dockerfile) |
| `backend` | `intervo-backend:local` | [`backend/Dockerfile`](../backend/Dockerfile) |
| `db` | `postgres:17.6-alpine` | official PostgreSQL image |

Measured image sizes (Phase 4): frontend ≈ 423 MB, backend ≈ 2.6 GB (CPU-only PyTorch, transformers, spaCy and the MiniLM embedding model, which is baked in so the app runs offline; [ADR-0005](decisions/0005-local-embeddings.md)). The optional `ml` training image is ≈ 2.7 GB.

### Multi-stage builds

Both Dockerfiles use **stages**. Early stages have the heavy build tools; the final stage copies in only what's needed to *run*:

- Backend: `builder` (installs Python packages into `/opt/venv`) → `test` (adds pytest, ruff, mypy and the tests) → `runtime` (venv + app code only).
- Frontend: `deps` (`npm ci`) → `builder` (`next build` with `output: "standalone"`) → `runtime` (the standalone server + static files only).

Result: smaller images and fewer tools available to an attacker. Both final images run as **non-root users** (`intervo`, uid 10001, for the backend; `node` for the frontend).

## 2. Docker Compose

[`docker-compose.yml`](../docker-compose.yml) describes all services, so one command manages the whole application:

```bash
docker compose up --build -d   # build images if needed, start everything in the background
docker compose ps              # list services and their health
docker compose down            # stop and remove containers (data is kept!)
```

### Start-up order without fragile sleeps

Each service has a **health check**, and `depends_on: condition: service_healthy` makes Compose wait:

1. `db` is healthy when `pg_isready` succeeds.
2. `backend` starts, runs `alembic upgrade head` (database migrations, see [`backend/docker-entrypoint.sh`](../backend/docker-entrypoint.sh)), then serves the API. It's healthy when `/api/health/ready` reports the database reachable **and** migrations at the latest version.
3. `frontend` starts once the backend is healthy.

Use `docker compose up -d --wait` to make the command itself wait until everything is healthy.

## 3. Networking: service names and ports

Compose puts all services on a private network where each **service name is a hostname**:

- The backend connects to the database at `db:5432`.
- The frontend's server-side proxy calls the backend at `http://backend:8000`.

**Port mapping** (`ports: "3000:3000"`) publishes a container port on your machine. Only the frontend is published. The database and backend are **not reachable from your machine or the internet**, which is safer. The browser reaches the API through the frontend's proxy at `http://localhost:3000/api/...`.

```mermaid
flowchart LR
    Browser -->|localhost:3000| frontend
    subgraph "Docker network: intervo_default"
        frontend -->|http://backend:8000| backend
        backend -->|db:5432| db[(db)]
    end
```

If port 3000 is already in use, set `FRONTEND_PORT=3001` in `.env` and run `docker compose up -d` again.

## 4. Environment variables

Settings come from `.env` (copied from [`.env.example`](../.env.example), which documents each one). Compose substitutes `${VARIABLE}` values into `docker-compose.yml`. Secrets like `POSTGRES_PASSWORD` are **never** baked into images: `.dockerignore` excludes `.env`, so they only exist in the running containers' environment.

After changing `.env`, apply it with:

```bash
docker compose up -d
```

Compose recreates only the containers whose configuration changed.

## 5. Volumes: why your data survives

Containers are disposable, but data must not be. Named **volumes** live outside containers:

| Volume | Mounted at | Holds |
|---|---|---|
| `intervo_pgdata` | `/var/lib/postgresql/data` in `db` | the whole database |
| `intervo_uploads` | `/data/uploads` in `backend` | uploaded CV files (`cv/<user id>/<random>.pdf\|docx`, readable only by the app user) |

`docker compose down` removes containers but **keeps volumes**. This was verified in Phase 2: a user registered, the stack was taken down and brought back up, and the same login cookie and profile still worked.

⚠️ `docker compose down -v` **deletes the volumes**, so all users and data are gone. Use it only to reset a development environment on purpose.

## 6. Logs

```bash
docker compose logs -f backend          # follow backend logs (Ctrl+C to stop)
docker compose logs --since 10m frontend
```

Backend logs are JSON, one line per request, each with a `request_id`. Every API response carries the same ID in the `X-Request-ID` header and in error bodies, so you can find exactly what happened:

```bash
docker compose logs backend | grep 0d6fbfbc8e22454f945a5eaf025c45c7
```

Passwords, cookies, CV text and answers are never logged.

## 7. Everyday tasks

| Task | Command |
|---|---|
| Rebuild after code changes | `docker compose up --build -d` |
| Restart one service | `docker compose restart backend` |
| Open a shell in the backend | `docker compose exec backend sh` |
| Open the database console | `docker compose exec db psql -U intervo -d intervo` |
| Run backend tests | `docker compose --profile test run --rm backend-test` |
| Run browser (e2e) tests | `docker compose --profile e2e run --rm e2e` (uses Playwright's official image) |
| Lint + type-check backend | `docker compose --profile test run --rm backend-test sh -c "ruff check . && mypy app"` |
| Interactive API docs | http://localhost:3000/api/docs |
| Reset everything (deletes data!) | `docker compose down -v` |

### Running tests in Docker

`backend-test` is a service in the `test` **profile**, so a normal `up` doesn't start it. It uses its own database, `intervo_test`, which the tests create automatically, so tests never touch your real data.

## 8. Database migrations

Migrations are versioned scripts in [`backend/alembic/versions/`](../backend/alembic/versions/) that change the database schema step by step. The backend applies them automatically on every start. Running them again is harmless: Alembic records the applied version in the `alembic_version` table and skips what's already done. Details: [DATABASE_DESIGN.md](DATABASE_DESIGN.md#migrations).

## 9. Resource requirements (measured in Phase 2)

- Docker Desktop VM in testing: 8 GB RAM, x86-64.
- Memory in use (Phase 4, measured): backend ≈ 740 MB (both models loaded), frontend ≈ 50 MB, database ≈ 45 MB. Training (`ml` profile) uses ≈ 0.8 GB more while it runs.
- Disk: ≈ 3 GB for the app images, plus ≈ 3 GB if you build the `ml` training image, plus build cache.
- No GPU needed: everything runs on the CPU. Training takes about 6 minutes.

## 10. Updating the application

```bash
git pull
docker compose up --build -d
```

New migrations run automatically when the backend restarts. Back up first ([DEPLOYMENT.md](DEPLOYMENT.md#backup-and-restore)).
