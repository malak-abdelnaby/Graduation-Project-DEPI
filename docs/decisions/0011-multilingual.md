# 0011. Multilingual platform: client-side i18n, RTL, language-aware AI, multilingual embeddings

- **Status:** Accepted
- **Date:** 2026-11-22

## Context
Intervo must work in English and Arabic (with Egyptian Arabic for conversation), be extensible to more languages, and keep AI behaviour in the user's chosen language. Next.js 16 runs with Cache Components; moving every route under `app/[lang]` would restructure the whole app.

## Options considered
1. `app/[lang]/…` routing with server dictionaries: SEO-friendly, but a large restructuring of a logged-in app with no SEO needs.
2. A third-party i18n library: extra dependency and Next 16 compatibility risk.
3. **A small typed in-repo i18n layer**: one dictionary per locale (TypeScript objects, so a missing Arabic key fails type-checking), a provider with `t()` and `Intl` formatters, `lang`/`dir` applied by a tiny inline script before first paint.

## Decision
Option 3. UI locales `en` and `ar`; the AI conversation language also supports `ar-EG` (Egyptian Arabic). The UI language, the interview language and the CV language are independent. Layout uses logical properties (`ms-*`, `pe-*`, `start`/`end`) so RTL mirrors automatically; code, numbers and technical terms are isolated with `dir="ltr"`/`<bdi>` where needed. Fonts: IBM Plex Sans Arabic alongside IBM Plex Sans.

On the backend every AI task receives the target language; a detected language is recorded but never silently overrides the user's choice. Measured layers that only work in English (rubric keyword coverage, the English ML model) are marked "not applicable" for other languages instead of producing misleading numbers. A multilingual embedding model (`paraphrase-multilingual-MiniLM-L12-v2`, Apache-2.0) is used for relevance in non-English answers and for job matching.

## Consequences
- Adding a language = one dictionary file + an entry in the language list (+ STT/TTS voices if wanted).
- Curated bank questions are English. For other languages they are translated by the LLM when the interview starts (stored with the session), or shown in English with a notice when no model is available.
