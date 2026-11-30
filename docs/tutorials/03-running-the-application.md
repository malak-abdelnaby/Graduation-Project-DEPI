# Tutorial 03: Running and exploring the application

> Tutorial 02 ("Understanding the codebase") arrives in Phase 3, once there is more code to tour. This tutorial only needs [Tutorial 01](01-first-time-setup.md).

## Learning objectives

- Use Intervo's working features: accounts and profile.
- Watch a request travel from the browser through the frontend proxy to the backend, with its request ID.
- Explore the API with its interactive documentation.
- See data survive a container restart.

## Prerequisites

Intervo running and healthy (Tutorial 01).

## Relevant files

| File | What to look for |
|---|---|
| [`frontend/src/app/api/[...path]/route.ts`](../../frontend/src/app/api/%5B...path%5D/route.ts) | The proxy that forwards `/api/*` to the backend |
| [`frontend/src/lib/api.ts`](../../frontend/src/lib/api.ts) | How the UI calls the API and handles errors |
| [`backend/app/auth/router.py`](../../backend/app/auth/router.py) | The `/api/auth/*` endpoints |
| [`backend/app/auth/service.py`](../../backend/app/auth/service.py) | The account rules (hashing, sessions) |
| [`backend/app/core/middleware.py`](../../backend/app/core/middleware.py) | Request IDs, request logging, CSRF check |

## Steps

### 1. Create an account in the browser

1. Open http://localhost:3000 and click **Sign up**.
2. Click **Create account** with the form empty. The browser checks your input first ([`validation.ts`](../../frontend/src/lib/validation.ts)) and shows an error under each field.
3. Fill in a name, email and a password of at least 10 characters, and submit. You land on the **Dashboard**.
4. Set a target role and seniority, and click **Save profile**.

### 2. Follow the request in the logs

In a terminal:

```bash
docker compose logs --since 5m backend
```

Each line is a JSON object like:

```json
{"level": "INFO", "logger": "intervo.request", "message": "request", "request_id": "54233371b5d247f4b9279ca115b75801", "method": "PUT", "path": "/api/profile", "status": 200, "duration_ms": 7.0}
```

Notice what is **not** there: no password, no cookie, no profile text. Logging those would be a privacy leak.

### 3. Explore the API documentation

Open http://localhost:3000/api/docs. FastAPI generates this page from the Pydantic schemas in the code. Expand **POST /api/auth/login** and look at the request schema: these are the exact fields the backend accepts.

> "Try it out" requests from this page are rejected with `403 csrf_header_missing`, because the page doesn't send the `X-Requested-With: intervo` header the backend requires. That's the CSRF protection doing its job ([ADR-0004](../decisions/0004-auth-email-password-sessions.md)). Use `curl` instead (next step).

### 4. Call the API with curl

Run these in Bash or Git Bash (on PowerShell, write `curl.exe`):

```bash
curl -i -H "X-Requested-With: intervo" -H "Content-Type: application/json" \
  -d '{"email":"nobody@example.com","password":"wrong password"}' \
  http://localhost:3000/api/auth/login
```

Expected: `HTTP/1.1 401`, an `x-request-id` header, and a body like:

```json
{"error":{"code":"invalid_credentials","message":"Email or password is incorrect.","request_id":"..."}}
```

Now send the same request **without** the `X-Requested-With` header. You get `403` and `csrf_header_missing`.

Send it 11 times quickly with the header and the 11th attempt returns `429 too_many_attempts`. That's the login rate limit: 10 attempts per 5 minutes **per email address**, plus a looser 100 per client IP (see [`auth/router.py`](../../backend/app/auth/router.py) and [`rate_limit.py`](../../backend/app/core/rate_limit.py)). Try a different email address and you're not blocked, because one person's mistakes don't lock out everyone else.

### 5. Prove the data is persistent

```bash
docker compose down
docker compose up -d --wait
```

Refresh the dashboard. You're still logged in and your profile is unchanged. The containers were destroyed and recreated, but the database files live in the `intervo_pgdata` **volume**, which `down` keeps ([DOCKER_GUIDE.md §5](../DOCKER_GUIDE.md#5-volumes-why-your-data-survives)).

### 6. Look inside the database (read-only)

```bash
docker compose exec db psql -U intervo -d intervo -c "SELECT email, left(password_hash, 30) AS hash_start FROM users;"
```

The hash starts with `$argon2id$`, so the actual password is stored nowhere.

## Expected behaviour (summary)

| Action | Result |
|---|---|
| Empty sign-up form | Field errors, no request sent |
| Valid sign-up | Redirect to Dashboard |
| `/dashboard` while logged out | Redirect to Log in |
| POST without CSRF header | 403 `csrf_header_missing` |
| 11 failed logins | 11th returns 429 |
| `down` then `up` | Still logged in, data intact |

## Troubleshooting

- **"The server is not reachable right now"** in the UI: the backend is down or restarting. Check `docker compose ps`.
- **`429` while experimenting:** wait 5 minutes, or restart the backend with `docker compose restart backend` (the limiter's counters live in memory).

## Exercise

Change your password in **Settings** while logged in from two different browsers (or one normal and one private window). What happens to the other window when you refresh it? Find the line in [`service.py`](../../backend/app/auth/service.py) responsible, and explain why it's a good security behaviour.

## Verify completion

You can explain in two sentences why the browser never talks to port 8000 directly, and you've found your own request in the backend logs by its `request_id`.
