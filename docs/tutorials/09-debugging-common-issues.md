# Tutorial 09: Debugging common issues

## Learning objectives

- Follow a repeatable method instead of guessing.
- Use Intervo's request IDs, health checks and logs to find where a problem is.
- Reproduce a problem in a test, so it stays fixed.

## Prerequisites

Intervo running ([Tutorial 01](01-first-time-setup.md)), and [Tutorial 04](04-following-an-interview-request.md) (the journey of a request).

## The method

1. **Observe:** what exactly happened? Note the error message, code and `request_id`.
2. **Locate:** which layer failed: browser, proxy, backend, database or model?
3. **Reproduce:** make it happen again on purpose, ideally with one command or a test.
4. **Fix:** change one thing.
5. **Prevent:** keep the reproduction as a test.

## Step 1: Observe

Every error from Intervo's API has the same shape:

```json
{"error": {"code": "database_unavailable", "message": "…", "request_id": "7b198b566b41465baccdb31fee462b2f"}}
```

In the browser, open developer tools (F12), go to **Network**, click the red request, and look at **Response**.

## Step 2: Locate the layer

Check from the outside in:

```bash
docker compose ps
curl http://localhost:3000/api/health/ready
docker compose logs backend | grep 7b198b566b41465baccdb31fee462b2f
```

| What you see | Where the problem is |
|---|---|
| A service isn't `healthy` | That container: read its logs |
| `502 backend_unavailable` / `504 backend_timeout` | Between the proxy and the backend: the backend is down or very slow |
| `503 database_unavailable`, or readiness says `"database": "unavailable"` | PostgreSQL |
| Readiness says `"migrations": "pending"` | Code is newer than the database schema: restart the backend so migrations run |
| A 4xx with a clear `code` | Usually your input: read the `message` |
| `500 internal_error` | A bug: the backend log line with that `request_id` has the full traceback |
| `ml_model.status: "fallback"` | Model loading: grep the logs for "could not be loaded" |

## Step 3: Practise on a real failure

Simulate a database outage:

```bash
docker compose stop db
curl -i http://localhost:3000/api/health/ready
```

Expected: `503` and `"database":"unavailable"`. Now try something that needs the database, such as logging in at http://localhost:3000/login. The UI shows "The service is temporarily unavailable". Find the matching log line:

```bash
docker compose logs --since 2m backend | grep "database unavailable"
```

Bring it back:

```bash
docker compose start db
curl http://localhost:3000/api/health/ready
```

Readiness returns to `ok` within seconds, without restarting the backend (`pool_pre_ping` in [`db/session.py`](../../backend/app/db/session.py) replaces dead connections).

## Step 4: Reproduce a bug in a test

Say you suspect hostile file uploads. Look at how [`test_hardening.py`](../../backend/tests/test_hardening.py) reproduces nine of them. Each is a few bytes built in the test, sent through the real API, with an exact expected error code. To add your case:

1. Add a line to the `parametrize` list: label, bytes, file name, expected code.
2. Run just that test:

```bash
docker compose --profile test run --rm --build backend-test pytest tests/test_hardening.py -k hostile
```

3. If it fails, you've reproduced the bug. Fix it, and the test keeps it fixed.

## Step 5: Debugging tools inside the containers

| Need | Command |
|---|---|
| Python shell with the app loaded | `docker compose exec backend python` |
| Database console | `docker compose exec db psql -U intervo -d intervo` |
| See which migration is applied | `docker compose exec db psql -U intervo -d intervo -c "SELECT * FROM alembic_version"` |
| Follow logs live | `docker compose logs -f backend` |
| More detailed logs | set `LOG_LEVEL=DEBUG` in `.env`, then `docker compose up -d` |
| Browser test traces | `npx playwright show-trace e2e/test-results/<test>/trace.zip` |

## Troubleshooting the troubleshooting

- **No log line for your request_id:** the request may never have reached the backend. Look for a 502/504 from the proxy (step 2).
- **Logs are noisy:** health checks are logged at DEBUG level only. At INFO, each line is one real request.

See [TROUBLESHOOTING.md](../TROUBLESHOOTING.md) for specific known problems and their verified fixes.

## Exercise

Stop the **backend** instead of the database (`docker compose stop backend`). Which status code does the browser get, from which component, and why can't that error have a `request_id` from the backend? (Hint: look at [`frontend/src/app/api/[...path]/route.ts`](../../frontend/src/app/api/%5B...path%5D/route.ts).) Start it again with `docker compose up -d --wait`.

## Verify completion

You can take a `request_id` from a browser error, find its log line, and name the layer that failed.
