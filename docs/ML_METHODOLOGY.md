# ML Methodology: answer-correctness model

> **Every number in this document was measured** by `python -m ml.train` on 2026-10-16 (model version `20261016-random_forest`). The source of truth is that run's [`metrics.json`](../backend/ml/artifacts/answer_correctness/20261016-random_forest/metrics.json) and [`model_card.json`](../backend/ml/artifacts/answer_correctness/20261016-random_forest/model_card.json). Retraining from scratch reproduced identical metrics (checked by running it twice). Background and dataset choice: [DATASET_FEASIBILITY.md](DATASET_FEASIBILITY.md) and [ADR-0003](decisions/0003-ml-task-short-answer-correctness.md).

## 1. The prediction task

| | |
|---|---|
| **Input** | a question, one or more reference answers, a candidate's answer |
| **Output** | one of `correct`, `partial`, `incorrect`, with class probabilities |
| **Derived score** | *expected correctness* = P(partial) × 0.5 + P(correct) × 1, between 0 and 1 |
| **Intended use** | practice feedback on **technical** interview questions that have a **curated** reference answer |
| **Not for** | behavioural answers; questions without a reference; judging communication, seniority, overall performance or hiring |

## 2. Data

| Dataset | Use | Licence | Size |
|---|---|---|---|
| SemEval-2013 Task 7, SciEntsBank + Beetle (5-way labels) | training and testing | CC BY-SA 3.0 | 8,910 training answers (182 questions); 5 test splits, see below |
| Mohler et al. 2011, CS short answers (v2.0) | transfer evaluation only | GPL statement on authors' page | 2,273 answers, 81 questions, scores 0–5 from two graders |

Both files are downloaded by [`ml/download_data.py`](../backend/ml/download_data.py) and checked against pinned SHA-256 hashes. They are never committed. Counts and checks: [`reports/data_validation.md`](../backend/ml/reports/data_validation.md).

### Label definitions

SemEval's human annotators judged each student answer against the reference answer(s). The 5-way labels were mapped to 3 classes **before training** ([`app/ml/labels.py`](../backend/app/ml/labels.py)):

| SemEval label | Intervo class |
|---|---|
| correct | correct |
| partially_correct_incomplete | partial |
| contradictory, irrelevant, non_domain | incorrect |

Training class balance: 3,673 correct · 2,243 partial · 2,994 incorrect.

### Known data limitations

- **Domain shift:** school science and electricity answers, written by students. Interview answers differ in topic, length and style.
- **Population:** US school students, English only. Performance on non-native or very informal English is unmeasured.
- **Label noise:** human graders disagree. On Mohler, the two graders correlate at Spearman ρ = 0.60.
- **516 duplicate rows** (identical answers to the same question with the same label). Duplicates stay inside one question, so grouped splitting keeps them on one side and they can't leak between training and test.

## 3. Features

Ten features compare the answer with the reference and the question: lexical (TF-IDF cosine, word recall and precision, new-information recall, question-word share, negation mismatch), semantic (MiniLM similarity to the reference and to the question), and length. Definitions are in [`app/ml/features.py`](../backend/app/ml/features.py), and explanations in [NLP_GUIDE.md](NLP_GUIDE.md). **No identifiers** (question IDs, topics) and nothing about the person are used.

## 4. Models, splitting and leakage prevention

| Model | Role | Settings searched |
|---|---|---|
| majority class | baseline | none |
| TF-IDF threshold (depth-2 tree on `tfidf_cosine`) | baseline | none |
| logistic regression (standardised features) | candidate | C ∈ {0.1, 1, 10} × class weight ∈ {none, balanced} |
| random forest (300 trees) | candidate | max depth ∈ {none, 12} × min leaf ∈ {1, 5} × class weight ∈ {none, balanced subsample} |

**How data leakage is prevented:**

1. Training uses the official SemEval **train** split only. The test splits were used exactly once, after model selection was frozen.
2. Cross-validation is **5-fold `GroupKFold` by question** (shuffled, seed 42): all answers to a question are on the same side of every split, which mimics "new question" conditions.
3. The TF-IDF vocabulary is part of the pipeline and is **re-fitted inside every fold** on that fold's training part only. Embeddings come from a fixed pre-trained model that is never fitted on our data.
4. The data validation confirms that **no question appears in both train and the unseen-questions or unseen-domains tests**.
5. XGBoost was **not** tried. The brief allows it only if justified, and the random forest's gain over logistic regression was modest (+0.02 macro-F1 in CV), which gives no sign that more model capacity is the bottleneck.

**Selection metric: macro-F1.** It averages F1 over the three classes equally, so a model can't score well by ignoring the "partial" class.

## 5. Results

### Cross-validation (training data, used for selection)

| Model | CV macro-F1 (mean ± sd) | Best settings |
|---|---|---|
| majority | 0.196 ± 0.017 | |
| TF-IDF threshold | 0.390 ± 0.018 | |
| logistic regression | 0.520 ± 0.018 | C = 0.1, balanced |
| **random forest** | **0.541 ± 0.017** | depth 12, min leaf 5, balanced subsample |

The random forest had the best CV score, so it was selected.

### Held-out tests (each model evaluated once): macro-F1 / accuracy

| Test split | majority | TF-IDF threshold | log. regression | **random forest** |
|---|---|---|---|---|
| beetle · unseen answers | 0.191 / 0.40 | 0.419 / 0.56 | 0.586 / 0.63 | **0.631 / 0.67** |
| sciEntsBank · unseen answers | 0.201 / 0.43 | 0.397 / 0.53 | 0.472 / 0.48 | **0.562 / 0.58** |
| beetle · unseen questions | 0.197 / 0.42 | 0.414 / 0.56 | 0.483 / 0.52 | **0.506 / 0.54** |
| sciEntsBank · unseen questions | 0.194 / 0.41 | 0.403 / 0.54 | 0.521 / 0.52 | **0.548 / 0.56** |
| **combined · unseen questions (acceptance)** | 0.196 / 0.42 | 0.409 / 0.55 | 0.506 / 0.52 | **0.528 / 0.55** |
| sciEntsBank · unseen domains | 0.197 / 0.42 | 0.412 / 0.55 | 0.521 / 0.55 | **0.554 / 0.59** |

As expected, *unseen answers* (questions seen in training) scores highest. *Unseen questions* is the realistic setting for Intervo.

**Acceptance rule:** the selected model must beat both baselines in macro-F1 on the combined unseen-questions test. 0.528 > 0.409 → **accepted**.

### Per class (random forest, combined unseen questions, 1,552 answers)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| incorrect | 0.636 | 0.421 | 0.507 | 560 |
| partial | 0.348 | 0.519 | 0.417 | 347 |
| correct | 0.652 | 0.671 | 0.662 | 645 |

Confusion matrix (rows = true, columns = predicted: incorrect, partial, correct):

```
incorrect  236  194  130
partial     66  180  101
correct     69  143  433
```

How to read this: the model is most reliable at recognising **correct** answers. It often calls incorrect answers "partial" (194 of 560), and "partial" predictions are right only about a third of the time (precision 0.35). In product terms, a "partial" verdict should be shown as uncertain.

### Transfer to computer-science answers (Mohler): Spearman ρ with the human average score

| Predictor | ρ |
|---|---|
| **random forest** (expected correctness) | **0.581** |
| logistic regression | 0.525 |
| raw `tfidf_cosine` feature alone | 0.544 |
| raw `embed_cosine_ref` feature alone | 0.483 |
| TF-IDF threshold baseline | 0.409 |
| *two human graders vs each other* | *0.601* |

On CS answers the model's ranking is close to how well two humans agree, but it is only modestly better than a single TF-IDF similarity. Part of this is that Mohler scores are skewed: the average score is 4.18 out of 5, and 80% of answers are graded 4 or 5.

### Feature importance (random forest, mean decrease in impurity)

`embed_cosine_ref` 0.16 · `tfidf_cosine` 0.14 · `length_ratio` 0.12 · `ref_token_recall` 0.11 · `new_info_recall` 0.11 · `embed_cosine_question` 0.11 · `answer_token_precision` 0.09 · `log_answer_tokens` 0.08 · `question_token_share` 0.05 · `negation_mismatch` 0.02.

Importance shows what the forest *used*, not what *causes* correctness. Similarity and length features dominate, which matches the observation in [NLP_GUIDE §6](NLP_GUIDE.md#6-try-it-yourself) that similarity can be fooled by answers that reuse the question's words.

## 6. Limitations and potential bias

1. **Moderate accuracy:** macro-F1 0.53 on new questions means many predictions are wrong. Intervo must show this as a hint ("ML estimate"), never as a grade, and always alongside the other evaluation layers ([ADR-0008](decisions/0008-scoring-contract.md)).
2. **Domain shift:** tested on science (SemEval) and introductory CS (Mohler) answers, not on real interview answers. A consented, expert-rated interview dataset is the planned fix (ADR-0003, post-MVP).
3. **Length sensitivity:** `length_ratio` is the third most important feature. Longer answers may be favoured even when they add nothing, so verbose candidates could benefit.
4. **Overlap bias:** answers that reuse the reference's wording are favoured over correct answers in different words, which may disadvantage candidates who explain things in their own terms or in non-native English.
5. **One reference per question at runtime:** SemEval often has several references, and Intervo's bank has one. Fewer references can make correct-but-different answers look worse.
6. **No protected attributes** are used as inputs, but bias can still enter through language style. This hasn't been measured, because the data has no demographic information.

## 7. Reproducing the experiment

```bash
docker compose --profile ml build ml
docker compose --profile ml run --rm ml python -m ml.download_data
docker compose --profile ml run --rm ml python -m ml.validate_data
docker compose --profile ml run --rm ml python -m ml.train
```

Expected runtime: about 6 minutes on a laptop CPU (measured 378 seconds). The run overwrites `reports/last_training_run.json` and, if accepted, writes `artifacts/answer_correctness/<date>-<model>/` and updates `CURRENT`. With the same data hashes, code, seed and library versions (all recorded in the model card), the metrics come out identical. The `model.joblib` file's bytes may differ, because Python pickles aren't byte-stable, but its predictions don't.

Step-by-step explanations: [ML_PIPELINE_GUIDE.md](ML_PIPELINE_GUIDE.md) and [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md).
