# 0013. Job recommendations from legitimate public job APIs, with explainable hybrid ranking

- **Status:** Accepted
- **Date:** 2026-11-22

## Context
Users need many relevant openings, not a handful, from sources Intervo may legally use, with explainable match scores.

## Options considered (availability and terms checked 2026-11-22)

| Source | Access | Terms that matter | Decision |
|---|---|---|---|
| Arbeitnow | Public JSON, no key, 300/page | Free, link back | Enabled |
| Himalayas | Public JSON, search + cursor | Visible link to the source, unchanged apply link, remove expired jobs, no re-syndication | Enabled |
| Jobicy | Public JSON | Credit with a link; apply buttons go to the original URL | Enabled |
| RemoteOK | Public JSON | Link back and mention the source | Enabled |
| Greenhouse / Lever / Ashby boards | Public per-company posting APIs | Public data published for candidates | Enabled for a configurable list of companies |
| Adzuna | Free API key | Attribution | Enabled only when keys are configured |
| Jooble | API key on request | — | Enabled only when a key is configured |
| Remotive | Public JSON | Forbids showing listings in exchange for sign-ups; ≤4 requests/day | **Opt-in only** (Intervo requires an account) |
| LinkedIn | No public job-search API; partner APIs are for posting jobs; automated scraping violates the User Agreement | — | **Not integrated** |

## Decision
- A `JobProvider` interface (search by query/location/remote/page → normalised listings) per source, run concurrently with timeouts, per-provider minimum intervals and a DB-backed cache. Hosts are fixed; company identifiers are validated by pattern; no user-supplied URL is ever fetched (SSRF).
- Listings are stored with a fingerprint (normalised title + company + location) for cross-provider de-duplication, `expires_at`/`last_seen_at` for expiry, and source attribution shown on every card with the original apply link unchanged.
- Ranking is a documented weighted sum of components in 0–1: required/preferred skill match, title/role similarity, semantic similarity (multilingual embeddings, NumPy cosine), seniority fit, experience fit, location/remote fit, interview-performance signal and recency. Scores are rounded to 5 points and shown with the component breakdown, matching skills, missing skills and concerns.
- No pgvector for now: the cached pool (hundreds to low thousands of listings) is small enough for in-process vectors.

## Consequences
- Coverage depends on the public sources (remote-heavy, international); more company boards can be added in configuration.
- Terms can change: each provider can be switched off with `JOB_PROVIDERS`, and attribution is built into the UI.
