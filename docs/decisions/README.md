# Architecture Decision Records (ADRs)

An **ADR** is a short note recording *one* important technical decision: the situation, the options we considered, what we chose, and what that choice costs us. Code shows *what* was built. ADRs explain *why*, so a future contributor (or student) doesn't have to guess, and doesn't undo a decision without knowing the reasons behind it.

## Index

| # | Decision | Status |
|---|---|---|
| [0001](0001-modular-monolith.md) | Modular monolith: Next.js + FastAPI + PostgreSQL as three Compose services | Accepted |
| [0002](0002-mock-llm-provider-first.md) | Start with a deterministic mock LLM behind a provider interface | Accepted (revisit at release) |
| [0003](0003-ml-task-short-answer-correctness.md) | ML task: technical-answer correctness against a reference answer | Accepted |
| [0004](0004-auth-email-password-sessions.md) | Email + password with server-side sessions in an httpOnly cookie | Accepted |
| [0005](0005-local-embeddings.md) | Local CPU embeddings with `all-MiniLM-L6-v2` | Accepted |
| [0006](0006-model-artifact-management.md) | Versioned model artifacts with a model card and a labelled fallback | Accepted |
| [0007](0007-curated-question-bank.md) | Curated question bank with reference answers and rubrics | Accepted |
| [0008](0008-scoring-contract.md) | Four-layer scoring contract with no unexplained blended score | Accepted (amended by 0012) |
| [0009](0009-local-llm-ollama.md) | Local open-weights LLM through Ollama, mock kept as fallback | Accepted (supersedes the mock-only part of 0002) |
| [0010](0010-speech-stack.md) | faster-whisper STT, pluggable TTS, turn-based voice transport | Accepted |
| [0011](0011-multilingual.md) | Client-side i18n, RTL, language-aware AI, multilingual embeddings | Accepted |
| [0012](0012-ai-rubric-assessment.md) | AI rubric assessment as a fifth, separately labelled layer | Accepted |
| [0013](0013-job-recommendations.md) | Job recommendations from legitimate public APIs with explainable ranking | Accepted |

## How to write a new ADR

1. Copy the template below into `NNNN-short-title.md`, using the next number.
2. Keep it short: one page is plenty.
3. Never edit an accepted ADR's decision. If the decision changes, write a new ADR that **supersedes** it, and set the old one's status to `Superseded by NNNN`.
4. Add it to the index above.

```markdown
# NNNN. Title

- **Status:** Proposed | Accepted | Superseded by NNNN
- **Date:** YYYY-MM-DD

## Context
What problem or constraint forces a decision?

## Options considered
1. Option A: pros / cons
2. Option B: pros / cons

## Decision
What we chose, in one or two sentences.

## Consequences
What gets easier, what gets harder, and what we must now do.
```
