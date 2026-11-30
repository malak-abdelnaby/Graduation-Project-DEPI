# 0004. Email + password with server-side sessions in an httpOnly cookie

- **Status:** Accepted
- **Date:** 2026-10-16

## Context
Intervo stores personal data: CVs, answers and reports. It needs multiple users and server-side authorisation. The owner chose email + password. Deployment must not depend on external identity providers.

## Options considered
1. **JWT access tokens in browser storage.** Stateless, but tokens in `localStorage` can be stolen through XSS, and revoking them (logout, password change) needs extra machinery.
2. **JWT in an httpOnly cookie.** Safer storage, but revocation is still awkward.
3. **Opaque session ID in an httpOnly cookie, with sessions stored in PostgreSQL.** Easy to revoke (delete the row), simple to explain, and only one extra database lookup per request.

## Decision
Option 3.

- Passwords are hashed with **argon2id** (`argon2-cffi`). The minimum length is 10 characters, and there are no composition rules (in line with NIST SP 800-63B).
- The session token is 32 random bytes. **Only its SHA-256 hash is stored** in the database, so a database leak doesn't expose live sessions.
- The cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` when `COOKIE_SECURE=true` (on by default outside development). It is named `intervo_session`.
- Sessions expire after inactivity (default 7 days, `SESSION_TTL_HOURS`). Logout deletes the row.
- **Same-origin:** the browser calls `/api/*` on the Next.js origin, and Next.js proxies to the backend. That keeps CORS closed by default.
- **CSRF:** state-changing requests must carry the `X-Requested-With: intervo` header. A cross-site HTML form can't add a custom header, and `SameSite=Lax` blocks cross-site POST cookies anyway.
- Login is rate-limited per IP and per email. Error messages don't reveal whether an email address exists.
- **Every** resource query is scoped to the current user's ID in the service layer (authorisation is never only a frontend concern).

## Consequences
- No external dependency. Works offline.
- Password reset by email would need an email service, so it's **out of MVP scope**. A logged-in user can change their password, and the docs explain how an operator can reset one through the CLI.
- Multiple backend replicas work automatically, because sessions live in Postgres.
