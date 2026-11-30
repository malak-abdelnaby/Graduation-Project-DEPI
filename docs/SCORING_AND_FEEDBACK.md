# Scoring and Feedback: how Intervo produces a report

This document defines **every value** Intervo shows about an answer: what it means, how it's calculated, its scale, its limitations, and whether it can be compared across sessions. It follows the scoring contract in [ADR-0008](decisions/0008-scoring-contract.md).

**Methodology version: `eval-1`** ([`app/evaluation/pipeline.py`](../backend/app/evaluation/pipeline.py), `METHODOLOGY_VERSION`). Any change to a formula or threshold below must bump this version and update this document in the same change.

## 1. Four layers, never blended

Every answer is evaluated right after it's submitted (the answer is stored first, so a failure in evaluation can never lose it). The result is saved in the `evaluations` table, one column per layer:

| Layer | Label in the UI | Produced by | Kind of claim |
|---|---|---|---|
| 1 · `metrics` | **Measured** | fixed rules in [`pipeline.py`](../backend/app/evaluation/pipeline.py), [`rubric.py`](../backend/app/evaluation/rubric.py) | exact counts of simple things |
| 2 · `nlp` | **Language analysis** | MiniLM embeddings, the skills matcher | approximate similarity |
| 3 · `ml` | **ML estimate** (or **Heuristic estimate**) | the trained model ([ML_METHODOLOGY](ML_METHODOLOGY.md)) | a statistical prediction |
| 4 · `feedback` | **Template feedback** | the LLM provider (mock today) | generated text explaining layers 1–3 |

There is **no overall interview score**. Combining a keyword count, a similarity and a model probability into one number would need weights that haven't been validated, and it would suggest a precision the system doesn't have.

```mermaid
flowchart LR
    A[answer text] --> M[1 · metrics<br/>words, rubric keywords,<br/>example, numbers]
    A --> N[2 · nlp<br/>similarity to question/reference,<br/>skills mentioned]
    A --> L[3 · ml<br/>correct / partial / incorrect<br/>only if a reference exists]
    M --> F[4 · feedback<br/>text only, built from 1–3]
    N --> F
    L --> F
```

## 2. Layer 1: measured (deterministic)

| Value | Meaning | Calculation | Scale | Limitations |
|---|---|---|---|---|
| `word_count` | answer length | number of tokens matching `[a-z0-9]+('[a-z]+)?` | 0+ | Counts words, not substance |
| `sentence_count` | number of sentences | `.`, `!` or `?` followed by a space or the end; at least 1 if there are words | 0+ | Punctuation-dependent |
| `rubric.covered / total` | key points found | a point is covered if any of its keywords appears **at the start of a word** (keywords of ≤3 letters must be whole words), case-insensitive | 0..total | Misses points made in other words; can't tell whether the point is *correct* |
| `rubric.ratio` | share of key points found | `covered / total` | 0–1 | as above |
| `has_example` | contains an example | regular expression for phrases like "for example", "e.g.", "when I", "at my last…" | yes/no | Phrase-based, can be fooled |
| `has_numbers` | contains a digit | `\d` anywhere | yes/no | Any digit counts |

**Follow-ups:** a main question's **final rubric coverage** also counts a key point as covered if the candidate covered it in the follow-up answer about that point ([`reports/service.py`](../backend/app/reports/service.py), `_final_coverage`). Example: 0 of 4 points in the main answer, plus a follow-up that covered the one missing point it asked about, gives a final coverage of 1/4 = 25%.

**Comparable across sessions?** Yes, for the same question and the same methodology version. Across *different* questions only roughly, because rubrics differ in size and difficulty.

## 3. Layer 2: language analysis (NLP)

| Value | Meaning | Calculation | Scale | Limitations |
|---|---|---|---|---|
| `relevance_to_question.similarity` | how close the answer's meaning is to the question's | cosine similarity of MiniLM embeddings | about −1..1, typically 0–0.8 | Rewards being on-topic, not being right ([NLP_GUIDE §4](NLP_GUIDE.md#4-semantic-similarity-do-the-texts-mean-the-same-thing)) |
| `relevance_to_question.level` | the same, as a word | **high** ≥ 0.5 · **medium** ≥ 0.3 · **low** < 0.3 | 3 levels | Thresholds chosen by hand, **not calibrated** against human judgements |
| `similarity_to_reference` | meaning similarity to the reference answer | cosine of embeddings (stored, not displayed) | about −1..1 | as above |
| `skills_mentioned` | taxonomy skills named in the answer | spaCy PhraseMatcher over [`skills.yaml`](../backend/app/nlp/data/skills.yaml) | list | Context-blind ("I've never used Java" counts as Java) |

## 4. Layer 3: ML estimate

Only for questions with a **curated reference answer** (technical questions from the bank). Otherwise the value is `null`, and the UI says "Not applicable".

| Value | Meaning | Scale |
|---|---|---|
| `label` | the most likely class: `correct`, `partial` or `incorrect` (compared with the reference) | 3 classes |
| `probabilities` | the model's probability for each class | 0–1, sums to 1 |
| `expected_correctness` | P(partial)·0.5 + P(correct)·1 | 0–1 |
| `method` | `ml_prediction`, or `heuristic_fallback` if no model could be loaded | |
| `model_version` | e.g. `20261016-random_forest` | |

**Reliability (measured):** macro-F1 0.53 on new questions, and "partial" predictions are right only about a third of the time ([ML_METHODOLOGY §5](ML_METHODOLOGY.md#5-results)). The UI calls it an *estimate* and "a hint, not a grade".

**Fallback** (`heuristic_fallback`): if the model can't be loaded, the label comes from a fixed rule on the share of reference words found (≥ 0.6 correct, ≥ 0.3 partial, otherwise incorrect), with no probabilities. It's labelled "Heuristic estimate".

**Comparable across sessions?** Only when `model_version` is the same.

## 5. Layer 4: generated feedback

Produced by the LLM provider from layers 1–3 (today the **mock** provider, see [LLM_INTEGRATION_GUIDE.md](LLM_INTEGRATION_GUIDE.md)):

| Field | Content |
|---|---|
| `assessment` | one to three sentences restating the measured results in words |
| `strengths` | key points covered, use of an example or numbers |
| `improvements` | key points missing, too short (< 40 words), no specific example in a behavioural answer |
| `example_answer` | technical: the curated **reference answer**; behavioural: a **STAR structure template** (labelled differently in the UI) |
| `practice` | short exercises built from the missing points |
| `structure_tip` | the STAR reminder, for behavioural and situational questions only |

**Rules:** the output schemas contain **only text** (a test enforces it). The generated layer can't produce a score or a probability, and it can only restate the ML label it was given. If generation fails, the other three layers are still stored and the UI says the written feedback couldn't be generated.

**Why an LLM judgement isn't a supervised model prediction:** the ML estimate comes from a model trained and *measured* against human labels, with a known error rate. An LLM's opinion has no such measurement for this task. That's why a real LLM, when added, will only *explain* layers 1–3, never replace them.

## 6. The session report

Built from the stored evaluations when the interview is completed (`GET /api/interviews/{id}/report`), then **saved and frozen** in `session_reports`. Later code changes don't alter an old report.

| Section | Calculation | Layer |
|---|---|---|
| Questions answered | count of answered main questions + follow-ups | measured |
| Key points covered | mean *final* rubric coverage over main questions | measured |
| Competencies | for each competency tag: mean final rubric coverage of the main questions with that tag | measured |
| Strongest areas | up to 2 competencies with coverage ≥ 60% | measured |
| Recurring gaps | up to 5 rubric points still missed after follow-ups, most frequent first | measured |
| Technical answers vs reference | count of each ML label | ML (or heuristic) |
| Job requirements | the job's **required** skills split into "mentioned in at least one answer" and "not discussed" | NLP |
| Summary, what to practise next | generated from the values above | template feedback |
| How this report works | methodology, bank, model and provider versions, plus the limitations | — |

Thresholds (60% strong, 50% weak) are in [`reports/service.py`](../backend/app/reports/service.py). They are conventions for presenting results, **not validated cut-offs**.

## 7. Comparing sessions

Two reports can be compared directly only if they share `methodology_version` (and `model_version` for ML values). Even then, different questions make coverage percentages only roughly comparable.

The **progress page** (`GET /api/progress`, [`reports/progress.py`](../backend/app/reports/progress.py)) enforces this. Key-point coverage and competency averages use only reports with the current methodology version. The ML trend uses only interviews whose technical answers were all scored by the currently loaded model. Everything else is counted as "excluded" and explained on the page. Competency averages weight each interview by its number of questions in that competency.

## 8. Worked example (real output, 2026-10-16)

Question be-001 ("What is a database index…"). Answer: *"Not sure."* Its follow-up answer covered how an index speeds up lookups.

- **Measured:** 0/4 key points; 2 words; no example. Final coverage including the follow-up: 1/4 = 25%.
- **Language analysis:** relevance **low** (similarity 0.10).
- **ML estimate:** `incorrect` (P = 0.98), model `20261016-random_forest`.
- **Template feedback:** *"Your answer touched on 0 of the 4 key points this question looks for (keyword check). The ML estimate suggests it differs substantially from the reference answer. Treat this as a rough guide, not a grade. Parts of it may not address the question directly."*

Every sentence of the feedback traces back to a measured value above. That's the point of the contract.
