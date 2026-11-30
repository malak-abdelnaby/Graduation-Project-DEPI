# Deployment

How to run Intervo on another machine, verify it, back it up and shut it down.

> **Verification status (Phase 8, 2026-10-16):** every command below was run successfully on Windows 11 + Docker Desktop 29.4 (x86-64, Linux containers), including a **clean-environment run**: a fresh `git clone`, a new `.env`, a `--no-cache --pull` build and empty volumes, under a separate Compose project name so no existing data or images were reused. All ten checks passed after two fixes the run uncovered; results are in [RELEASE_READINESS.md](RELEASE_READINESS.md).
> **Not verified:** macOS, Linux hosts, ARM64 (Apple Silicon) and a physically separate machine (none was available).

## 1. Prerequisites

| Requirement | Notes |
|---|---|
| Docker Engine + Docker Compose v2 | Docker Desktop on Windows/macOS. Check with `docker compose version`. |
| ~2 GB free RAM for Docker | Measured: backend ≈ 0.5 GB right after start-up and up to ≈ 0.75 GB in use (both models loaded), frontend ≈ 55 MB, database ≈ 45 MB. Give Docker 4 GB if you also train models. Tested with an 8 GB Docker VM. |
| ~6 GB free disk | Images: backend ≈ 2.6 GB, frontend ≈ 0.42 GB, PostgreSQL ≈ 0.4 GB; plus Docker's build cache and your data. The optional `ml` and `test` images add ≈ 2.7 GB and ≈ 2.9 GB. |
| Internet during the **build** | Downloads base images, packages and the MiniLM embedding model (≈ 11 minutes for a first build without cache, measured). Running the app needs none. |
| Git | To clone the repository (or download a ZIP). |
| CPU | x86-64 (verified). No GPU: inference and training run on the CPU. |

No Python, Node.js or PostgreSQL installation is needed on the host.

## 2. Configure

```bash
cp .env.example .env
```

Edit `.env`:

| Variable | What to set |
|---|---|
| `POSTGRES_PASSWORD` | **Required.** Long random value, letters and digits only. |
| `APP_ENV` | `development` on your own computer; `production` on a server. |
| `COOKIE_SECURE` | Set to `true` when users reach Intervo over **HTTPS**. Leave empty on plain `http://localhost`. |
| `FRONTEND_PORT` | Change if 3000 is already used. |

> ⚠️ Don't change `POSTGRES_PASSWORD` after the first start. PostgreSQL stores the password inside the `pgdata` volume when it first creates the database, so a new value in `.env` won't match. To change it later, run `ALTER USER intervo PASSWORD '...'` in `psql` first, then update `.env`.

## 3. Start

```bash
docker compose up --build -d --wait
```

`--wait` returns once all services report healthy.

## 4. Verify

```bash
docker compose ps
```

Expect `db`, `backend` and `frontend` all `(healthy)`. Then check readiness:

```bash
curl http://localhost:3000/api/health/ready
```

Expected response:

```json
{"status":"ok","checks":{"database":"ok","migrations":"ok"},"ml_model":{"status":"loaded","version":"20261016-random_forest"}}
```

`"ml_model": {"status": "fallback"}` means the trained model couldn't load. The app still works, with clearly labelled heuristic estimates; see [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

Finally, open http://localhost:3000, create an account, and check that the dashboard shows your name.

## 5. Serving on a real server (HTTPS)

Intervo's containers speak plain HTTP. On a public server, put a **reverse proxy** that terminates HTTPS in front of port 3000 (for example Caddy, nginx or Traefik), then set:

```
APP_ENV=production
COOKIE_SECURE=true
```

Configure the reverse proxy to **overwrite** `X-Forwarded-For` with the real client address (nginx: `proxy_set_header X-Forwarded-For $remote_addr;`). Intervo's per-IP login limit trusts that header. Without an overwriting proxy, a client can fake it, and Docker port publishing may make all clients look like one address. The strict per-email limit works either way ([`auth/router.py`](../backend/app/auth/router.py)).

A specific reverse-proxy setup is **not** provided or tested in this phase.

## 6. Shut down

```bash
docker compose down        # stops everything, keeps all data
docker compose down -v     # ⚠️ also DELETES all data volumes
```

## Backup and restore

The data lives in two places: the **database** (accounts, profiles, CV details, jobs, interviews and answers) and the **uploads** volume (CV files). Back up both.

These commands work the same in Bash, Git Bash, PowerShell and macOS/Linux terminals. Files are created inside the container first, then copied out with `docker compose cp`. This avoids shell problems with binary data and Windows path rewriting.

### Back up

```bash
mkdir backups
docker compose exec db sh -c "pg_dump -U intervo -d intervo --format=custom -f /tmp/intervo.dump"
docker compose cp db:/tmp/intervo.dump backups/intervo.dump
docker compose exec backend sh -c "tar czf /tmp/uploads.tgz -C /data/uploads ."
docker compose cp backend:/tmp/uploads.tgz backups/uploads.tgz
```

Keep the `backups/` folder somewhere safe and **off this machine**. It contains personal data, so treat it as confidential. (`backups/` is in `.gitignore` so it's never committed.)

### Restore

The services must be running. The restore replaces the current data.

```bash
docker compose cp backups/intervo.dump db:/tmp/restore.dump
docker compose exec db sh -c "pg_restore -U intervo -d intervo --clean --if-exists /tmp/restore.dump"
docker compose cp backups/uploads.tgz backend:/tmp/restore.tgz
docker compose exec backend sh -c "tar xzf /tmp/restore.tgz -C /data/uploads"
```

**Verified (Phase 8 drill, with the commands above exactly as written):**

| Scenario | Result |
|---|---|
| Restore in place: every user deleted and all CV files removed, then restored | All rows back (5 users, 2 interviews, 10 answers, 10 evaluations, 2 reports) and the CV file back with its owner and `600` permissions; the test user logged in and got a byte-identical frozen report |
| Restore on a "new machine": `docker compose down -v`, fresh empty volumes, `up`, then restore | Same result. `--clean --if-exists` replaces the empty schema the backend created at start-up |

Temporary files left in `/tmp` inside the containers disappear when the containers are recreated.

**Moving to another machine:** copy the two backup files across, follow sections 1–3 there with the **same** `POSTGRES_PASSWORD` or a new one (the dump doesn't contain it), then run the restore commands.

## 7. Updating

```bash
git pull
docker compose up --build -d --wait
```

Back up before updating. Migrations run automatically on backend start.

## 8. Supported environments

| Environment | Status |
|---|---|
| Windows 11 + Docker Desktop (WSL2), x86-64 | ✅ Verified, including a clean-environment run (Phase 8) |
| Linux x86-64 | ⏳ Expected to work; not yet verified |
| macOS Apple Silicon (ARM64) | ⏳ All base images publish ARM64 variants; not yet verified |

## 9. Troubleshooting

Quick reference. Fuller, verified explanations are in [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

| Symptom | Cause and fix |
|---|---|
| `Set POSTGRES_PASSWORD in .env` error | `.env` is missing or the variable is empty. Copy `.env.example` to `.env` and fill it in. |
| `port is already allocated` for 3000 | Another program uses port 3000. Set `FRONTEND_PORT=3001` in `.env`. |
| Backend stays `unhealthy` | Run `docker compose logs backend`. A failed migration or wrong database password is the usual cause (see the warning in section 2). |
| Can't stay logged in on `http://` | `COOKIE_SECURE=true` (or `APP_ENV=production` with `COOKIE_SECURE` empty) marks the cookie HTTPS-only. Browsers won't send it over plain HTTP to anything other than `localhost`, and some (e.g. Safari) not even there. Use HTTPS, or `APP_ENV=development` locally. |
| Pages show "The server is not reachable right now" | The frontend can't reach the backend. Check `docker compose ps` and the backend logs. |
