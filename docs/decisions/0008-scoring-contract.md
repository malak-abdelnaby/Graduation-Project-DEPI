# 0008. Four-layer scoring contract with no unexplained blended score

- **Status:** Accepted
- **Date:** 2026-10-16

## Context
The brief requires deterministic metrics, NLP features, supervised ML predictions and LLM output to stay separate and to be labelled. A single "87/100" number hides where it came from and suggests an accuracy the system doesn't have.

## Decision
Every evaluation result stores and displays values grouped by **layer**, and each value carries a `layer` tag:

| Layer | Tag | Examples | Who computes it |
|---|---|---|---|
| 1. Deterministic | `metric` | word count, rubric key points mentioned (exact or alias match), STAR section markers present, example and number present | pure Python rules |
| 2. NLP | `nlp` | semantic similarity to the question and to the reference, TF-IDF overlap, skill mentions | spaCy, TF-IDF, MiniLM |
| 3. Supervised ML | `ml_prediction` | `correct` / `partial` / `incorrect` with class probabilities, plus the model version | trained model (ADR-0003) |
| 3b. Fallback | `heuristic_fallback` | the same classes, from a fixed rule on layer-2 similarity | only when no model is loaded (ADR-0006) |
| 4. Generated text | `mock_llm` (later `llm`) | strengths, improvements, example answer, follow-up practice | the LLM provider (ADR-0002) |

Rules:

1. **Displayed scores are defined formulas over named inputs**, documented in `SCORING_AND_FEEDBACK.md`. Example: *Rubric coverage = key points covered ÷ key points in rubric*.
2. **No overall "interview score" that blends layers** in the MVP. The report shows per-layer values and per-competency summaries (averages of the same measure only).
3. Layer 4 may **explain** layers 1–3 but receives them as read-only input. It may never output a score, probability or metric. Its Pydantic output schema has no numeric score fields.
4. Each stored evaluation records `methodology_version`, `model_version` (or null) and `bank_version`. The dashboard compares sessions **only when the methodology versions match**, and otherwise shows the trend line broken, with an explanation.
5. Protected characteristics are never inputs: no name, gender, age, nationality or photo enters any scoring layer.

## Consequences
- Reports are more honest and more educational. Students can see which technique produced which number.
- No headline number to show off. The UI design has to make layered results easy to read.
- Changing any formula means bumping `methodology_version` and updating `SCORING_AND_FEEDBACK.md` in the same change.

## Amendment (Phase 8, 2026-10-16): what was actually built

The contract (separate layers, no blended score, text can't score, version-matched comparisons, no protected characteristics) is implemented as decided. The storage details differ:

- Layers are kept apart by **column**, not by a `layer` tag on each value: the `evaluations` table has `metrics`, `nlp`, `ml` and `feedback` columns ([`evaluation/models.py`](../../backend/app/evaluation/models.py)). The ML layer's `method` is `ml_prediction` or `heuristic_fallback`; generated text is identified by `llm_provider` (today `mock-v1`).
- Each evaluation stores `methodology_version` (`eval-1`), `model_version` and `llm_provider`. `bank_version` is stored once per interview, not per evaluation.
- Interviews scored with a different methodology version are **left out** of the progress trends, with a note saying how many and why, rather than drawn as a broken line ([`reports/progress.py`](../../backend/app/reports/progress.py)).
