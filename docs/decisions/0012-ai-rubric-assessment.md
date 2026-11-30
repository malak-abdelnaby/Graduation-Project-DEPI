# 0012. AI rubric assessment as a fifth, separately labelled evaluation layer

- **Status:** Accepted. Amends [ADR-0008](0008-scoring-contract.md) (its four layers are unchanged).
- **Date:** 2026-11-22

## Context
The v2 brief asks for an overall score and competency scores (technical knowledge, communication, clarity, relevance, problem solving, completeness, structure, technical accuracy, role suitability), linked to evidence, for text, voice and multilingual interviews. ADR-0008 forbids blending different layers into one unexplained number and forbids generated text from producing scores.

## Decision
Add **layer 5, `ai_assessment`**, produced only by a real LLM, never by the mock:
- A fixed rubric: each dimension is scored 1–5 against written anchors (in the prompt and in [SCORING_AND_FEEDBACK](../SCORING_AND_FEEDBACK.md)). Dimensions that don't apply to a question are omitted, not guessed.
- Every score must cite **verbatim evidence** from the answer. Quotes are verified against the transcript; a quote that doesn't match is dropped, and a dimension left without evidence loses its score.
- Session scores are plain means of per-answer dimension scores, converted to 0–100 and rounded to the nearest 5 (no false precision). "Overall" is the mean of the session dimension scores, labelled *AI rubric assessment*.
- Voice interviews add an **audio observations** layer computed by fixed rules (speaking pace, filler words, long pauses, repeated phrases). It never infers personality, emotion, confidence or intelligence.
- Each layer keeps its own column and label: *Measured*, *Audio observation*, *Language analysis*, *ML estimate*, *AI rubric assessment*, *Generated feedback*.

## Consequences
- Without a model, reports show layers 1–4 and explain that AI rubric scores need a local model.
- Provider and model are stored; progress trends compare like with like.
- `METHODOLOGY_VERSION` becomes `eval-2`.
