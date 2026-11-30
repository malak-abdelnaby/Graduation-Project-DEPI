# 0001. Modular monolith: Next.js + FastAPI + PostgreSQL as three Compose services

- **Status:** Accepted
- **Date:** 2026-10-16

## Context
Intervo must be easy to run on another machine (`docker compose up --build -d`), easy for students to understand, and still show real separation of concerns: CV processing, NLP, ML, LLM, evaluation and reporting. Expected load is small: individuals practising, not thousands of concurrent users.

## Options considered
1. **Microservices** (separate CV, NLP, ML and LLM services). Pros: independent scaling. Cons: network calls between every step, distributed failures, and far more Docker and debugging knowledge needed. Overkill for the load.
2. **One container running everything**, Postgres included. Pros: one image. Cons: the brief forbids bundling Postgres, and it's hard to upgrade or back up.
3. **Modular monolith.** One FastAPI backend split into internal modules with clear boundaries, plus a separate Next.js frontend and a separate PostgreSQL container.

## Decision
Option 3. The Compose services are `frontend`, `backend` and `db`. No background worker at first: answer evaluation runs within the request, with timeouts. We add a worker only if measured latency makes it necessary, and record that in a new ADR.

The browser talks **only to the frontend**. Next.js forwards `/api/*` to `http://backend:8000` over the internal Docker network, so cookies stay same-origin and CORS doesn't need opening up (see ADR-0004).

## Consequences
- Students can trace one request through one codebase.
- Module boundaries are enforced by convention and code review, not by the network, so we must keep imports one-directional (routes → services → repositories). `ARCHITECTURE.md` documents the rules.
- Scaling past one backend replica later needs shared rate-limit state (e.g. moving the in-process limiter into Postgres or Redis).
