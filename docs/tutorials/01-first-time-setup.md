# Tutorial 01: First-time setup

## Learning objectives

By the end you will have Intervo running on your computer and understand what each setup step did.

## Prerequisites

- A computer with **8 GB RAM or more** and about **3 GB free disk**.
- **Docker Desktop** (Windows/macOS) or Docker Engine with the Compose plugin (Linux). Install it from docs.docker.com, then start it.
- **Git** (optional: you can download the repository as a ZIP instead).

You do **not** need Python, Node.js or PostgreSQL. They all run inside containers.

## Relevant files

| File | Role |
|---|---|
| [`.env.example`](../../.env.example) | Template for your settings, with an explanation of each |
| [`docker-compose.yml`](../../docker-compose.yml) | Lists the three services and how they connect |
| [`backend/Dockerfile`](../../backend/Dockerfile), [`frontend/Dockerfile`](../../frontend/Dockerfile) | How each image is built |

## Steps

### 1. Check Docker works

```bash
docker compose version
```

You should see something like `Docker Compose version v2.x`. If you get "command not found" or a connection error, Docker Desktop isn't installed or isn't running yet.

### 2. Get the code

```bash
git clone <your-repo-url> intervo
cd intervo
```

### 3. Create your settings file

```bash
cp .env.example .env
```

On Windows PowerShell, `cp` works too (or use `copy .env.example .env` in Command Prompt).

Open `.env` in an editor and replace the `POSTGRES_PASSWORD` value with a long random string of letters and digits. To generate one:

```bash
python -c "import secrets; print(secrets.token_hex(24))"
```

No Python? Mash the keyboard for 40 letters and digits. It only needs to be hard to guess.

**Why?** The database must have a password, and passwords must never be stored in the repository. `.env` is listed in `.gitignore`, so Git won't commit it.

### 4. Build and start

```bash
docker compose up --build -d --wait
```

What happens:

1. Docker downloads the base images (Python, Node.js, PostgreSQL).
2. It builds the `backend` and `frontend` images, installing exact package versions.
3. It starts `db` and waits until PostgreSQL accepts connections.
4. It starts `backend`, which creates the database tables (a **migration**), then waits until the backend reports ready.
5. It starts `frontend`.

The first run takes a few minutes. Later runs reuse cached layers and are much faster.

### 5. Check the result

```bash
docker compose ps
```

## Expected behaviour

All three services show `(healthy)`:

```
NAME                 SERVICE    STATUS                    PORTS
intervo-backend-1    backend    Up 17 seconds (healthy)   8000/tcp
intervo-db-1         db         Up 14 minutes (healthy)   5432/tcp
intervo-frontend-1   frontend   Up 10 seconds (healthy)   0.0.0.0:3000->3000/tcp
```

Notice that only the frontend has a `0.0.0.0:3000->` mapping. The database and backend aren't reachable from outside Docker, on purpose.

Open **http://localhost:3000** and you'll see the Intervo landing page.

## Troubleshooting

| Problem | What it means |
|---|---|
| `Set POSTGRES_PASSWORD in .env` | Step 3 was skipped, or the value is empty. |
| `port is already allocated` | Something else uses port 3000. Set `FRONTEND_PORT=3001` in `.env`, run step 4 again, and open http://localhost:3001. |
| `backend` is `unhealthy` | Run `docker compose logs backend` and read the last lines. A database password mismatch after editing `.env` is common (see [DEPLOYMENT.md §2](../DEPLOYMENT.md#2-configure)). |
| Build fails while downloading | Check your internet connection and try again. The build needs internet; running the app doesn't. |

## Exercise

Stop everything with `docker compose down`, then start it again with `docker compose up -d --wait`. Notice that it's much faster the second time. Why? (Hint: which step was skipped?)

## Verify completion

```bash
curl http://localhost:3000/api/health/ready
```

You're done when it prints `{"status":"ok","checks":{"database":"ok","migrations":"ok"}}`. On Windows PowerShell, use `curl.exe` instead of `curl`.

**Next:** [Tutorial 03: Running the application](03-running-the-application.md).
