# 0002. Start with a deterministic mock LLM behind a provider interface

- **Status:** Accepted. **Revisit before release** (the project owner asked for this to come up again at the end)
- **Date:** 2026-10-16

## Context
The project owner chose **not to pick an LLM provider yet**. Intervo still needs question generation, explanations, improvement suggestions and example answers, and the test suite must never make paid API calls.

## Options considered
1. Commit to one provider now (Anthropic, OpenAI or local Ollama). This was postponed by the owner.
2. **A provider interface with a mock implementation first.** Every LLM task goes through one Python protocol (`LLMProvider`) with typed Pydantic inputs and outputs. The first implementation, `MockLLMProvider`, is deterministic and template-based.

## Decision
Option 2.

- `LLMProvider` exposes task-level methods, e.g. `generate_questions(...) -> QuestionSet` and `write_feedback(...) -> AnswerFeedback`, never "send this raw prompt". Real providers will build prompts internally and validate the model's JSON against the same Pydantic schemas.
- `MockLLMProvider` produces output from the curated question bank (ADR-0007), the rubric, and the deterministic and ML results. **It never invents facts or scores.** For example, "Your answer did not mention *time complexity*, which the rubric lists as a key point" is a template filled from measured rubric coverage.
- The provider is chosen with the `LLM_PROVIDER` environment variable (`mock` is the only valid value for now).
- **Every mock-generated text is labelled in the API (`source: "mock_llm"`) and in the UI** ("Template feedback: no AI model was used"), so nobody mistakes it for AI judgement.

## Consequences
- The app runs end to end, offline, with no API key and no cost.
- Feedback is less rich than a real LLM would give. This is a known, documented limitation, not a bug.
- Adding a real provider later means one new class, one config value, prompt templates and prompt-injection defences. The rest of the app doesn't change.
- `docs/LLM_INTEGRATION_GUIDE.md` and `docs/FAQ.md` must state clearly that no real LLM is connected.
- **Release checklist item:** ask the owner which real provider to add.

## Amendment (Phase 8, 2026-10-16): what was actually built

The decision stands; some details changed during Phases 5–8:

- `LLMProvider` has two task methods, `write_answer_feedback(...) -> AnswerFeedback` and `write_session_summary(...) -> SessionSummary` ([`llm/provider.py`](../../backend/app/llm/provider.py)). There is **no** `generate_questions`: questions come from the curated bank and rule-based templates ([ADR-0007](0007-curated-question-bank.md)), never from the provider.
- Every evaluation and report stores the provider's name in an `llm_provider` field (today `"mock-v1"`), not a `source: "mock_llm"` field. The UI labels the text "Template feedback" with the hint "Written from templates by a mock provider. No AI model was used."
- `LLM_PROVIDER` exists as a backend setting, but isn't passed through `docker-compose.yml` yet, since `mock` is its only valid value ([LLM_INTEGRATION_GUIDE §7](../LLM_INTEGRATION_GUIDE.md#7-configuration-and-changing-the-provider)).
- The real-provider question was raised at the end of the project, as agreed. **Owner decision (2026-10-17): keep the mock provider for this release.** A real provider can be added later through the steps in [LLM_INTEGRATION_GUIDE §7](../LLM_INTEGRATION_GUIDE.md#7-configuration-and-changing-the-provider) and a new ADR.
