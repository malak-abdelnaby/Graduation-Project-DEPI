#!/bin/sh
# Backend container start-up:
#   1. apply any pending database migrations (safe to run every time; no-op when up to date)
#   2. replace this shell with the web server (exec), so Docker's stop signal reaches it
set -e

echo "Applying database migrations..."
alembic upgrade head

echo "Starting API server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips "*"
