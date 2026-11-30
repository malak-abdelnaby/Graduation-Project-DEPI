# 0009. Local open-weights LLM through Ollama, with the mock kept as fallback

- **Status:** Accepted. Supersedes the "mock only" part of [ADR-0002](0002-mock-llm-provider-first.md); the provider interface from ADR-0002 stays.
- **Date:** 2026-11-22

## Context
Platform v2 needs generated behaviour that templates cannot provide: a conversational interviewer, contextual follow-ups, CV extraction beyond rules, rubric assessment with evidence, roadmaps and a career companion, in English and Arabic. The brief requires open-source, self-hosted inference and no paid APIs. The owner's earlier choice (keep the mock for release 1) was about hosted providers sending candidate data to third parties; a local model sends nothing anywhere.

## Options considered
1. Hosted API (Claude, OpenAI, …): best quality, but cost, an account, and candidate data leaving the machine. Rejected by the brief.
2. vLLM / llama.cpp server: excellent throughput, but heavier to operate on Windows laptops and duplicates what Ollama already wraps.
3. **Ollama** with an open-weights model: one binary, GPU/CPU automatic, JSON-schema structured output, already installed on the target machine.

## Decision
Option 3. `OllamaProvider` implements the existing `LLMProvider` protocol plus a generic `complete_json(system, user, schema)` used by the task definitions in `app/llm/tasks.py`. `LLM_PROVIDER=mock|ollama`; default model `qwen3.5:4b` (Apache-2.0, multilingual, ≈3.4 GB, fits an 8 GB GPU; ≈4 s per structured interviewer turn measured warm on an RTX 4060 Laptop). Larger models (`qwen3.5:9b`, `gemma4:12b-it-qat`) can be selected with `OLLAMA_MODEL`.

Rules carried over from ADR-0002/0008:
- Every task has a deterministic fallback; with `mock`, or when the model fails or times out, features keep working and say so.
- Outputs are validated against Pydantic schemas (Ollama `format` = the schema); invalid output is rejected and retried once.
- Untrusted text (CVs, answers, job descriptions, chat messages) is fenced as data, never as instructions ([SECURITY_AND_PRIVACY §AI](../SECURITY_AND_PRIVACY.md)).
- The provider name and model are stored with every generated result.

## Consequences
- Generated features need a running Ollama (host install, or the `ollama` Compose profile). Without it the app degrades to labelled rules.
- The first call after start-up can take minutes on a cold model → the backend warms the model in the background at start-up, and interactive calls use a shorter timeout (`LLM_INTERACTIVE_TIMEOUT_SECONDS`) with rule fallbacks.
- Tests never call a real model: the provider is exercised with `httpx.MockTransport`.
