# ML Pipeline Guide: from raw data to a prediction in the app

This guide walks through Intervo's machine-learning pipeline one step at a time, explaining each idea as it appears. For the scientific choices and the full results, see [ML_METHODOLOGY.md](ML_METHODOLOGY.md). For a hands-on run, see [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md).

```mermaid
flowchart LR
    A[download_data.py<br/>zip files + SHA-256 check] --> B[validate_data.py<br/>counts, labels, overlaps]
    B --> C[datasets.py<br/>tables of question, references,<br/>answer, label]
    C --> D[features.py<br/>10 numbers per answer]
    D --> E[train.py<br/>grouped CV: 2 baselines,<br/>2 candidates]
    E --> F[one-time test evaluation<br/>+ Mohler transfer]
    F -->|beats both baselines| G[artifacts/…/model.joblib<br/>+ model_card.json]
    G --> H[app/ml/inference.py<br/>loaded once at start-up]
    H --> I[prediction labelled<br/>ml_prediction + version]
    F -->|doesn't beat baselines| J[no artifact:<br/>labelled heuristic fallback]
```

All commands run inside Docker, so you don't need Python installed. The `ml` service mounts `backend/ml/` into the container, which means downloaded data, reports and artifacts appear on your machine.

## 1. Obtaining the data

```bash
docker compose --profile ml run --rm ml python -m ml.download_data
```

[`download_data.py`](../backend/ml/download_data.py) fetches two zip files and compares each one's **SHA-256 checksum** (a fingerprint of the exact bytes) with the value pinned in [`config.py`](../backend/ml/config.py). If even one byte differs, it refuses to continue. That guarantees everyone trains on identical data.

If a download fails because of a certificate problem (this happens with the Mohler server), the script tells you to download the file in your browser and save it in `backend/ml/data/raw/`. Certificate checking is never switched off, and the checksum still protects you.

## 2. Validating and cleaning

```bash
docker compose --profile ml run --rm ml python -m ml.validate_data
```

It writes [`reports/data_validation.md`](../backend/ml/reports/data_validation.md) and stops if a hard check fails:

- every label maps to one of our three classes;
- no empty answers;
- **no question appears in both training and an unseen-questions or unseen-domains test** (otherwise the test would be dishonest);
- the Mohler answer and score files line up.

Cleaning is light and done while parsing ([`datasets.py`](../backend/ml/datasets.py)): HTML entities decoded, `<br>` tags removed, whitespace normalised. Answers are **not** spell-corrected or rewritten, because the model should learn from realistic text.

## 3. Understanding the target variable

The **target** (or **label**) is what we want to predict: `correct`, `partial` or `incorrect`, compared with a reference answer.

- This is a **classification** task: the output is a category.
- **Regression** predicts a number instead (like a 0–5 grade). We use regression-style data only for Mohler, where we compare the model's *expected correctness* (a number made from the class probabilities) with human scores.

**Class imbalance:** when one class is much rarer than the others, a model can ignore it and still look accurate. Our training classes are 41% correct, 25% partial and 34% incorrect, mildly imbalanced. That's why we use **macro-F1** (see step 8) and try `class_weight="balanced"`.

## 4. Splitting the data

A model must be judged on data it has never seen. Intervo uses three layers:

1. **Official test splits.** These are held back completely and used **once**, at the end.
2. **Cross-validation on the training split.** The data is cut into 5 *folds*. The model trains on 4 and is scored on the 5th, five times in turn, and the average score guides choices.
3. **Grouping by question** (`GroupKFold`). All answers to one question stay in the same fold. Without this, the model could memorise question-specific wording and look better than it really is on new questions.

**Data leakage** means information from the evaluation data sneaking into training, which makes scores too optimistic. Grouping prevents one kind. The other prevention: the TF-IDF vocabulary is learned *inside* each fold, from that fold's training part only (`PairFeatureExtractor.fit`). A unit test checks that transforming new text doesn't change the learned vocabulary.

## 5. Extracting features

A model can't read text, so each answer becomes 10 numbers, the **features**: similarities to the reference and the question, word overlaps, lengths and negations. The definitions are at the top of [`app/ml/features.py`](../backend/app/ml/features.py), and the NLP behind them is in [NLP_GUIDE.md](NLP_GUIDE.md). **Feature engineering** means designing these numbers so they carry the signal the model needs.

The same file is used at training time and at runtime. That's deliberate: different code in the two places would give the model different inputs in production.

## 6. Building a baseline

A **baseline** is the simplest reasonable predictor. Any real model has to beat it, otherwise its complexity is pointless. Intervo has two:

- **Majority:** always predicts the most common class (`correct`).
- **TF-IDF threshold:** a depth-2 decision tree on one feature, which amounts to two learned cut-off values on word-overlap similarity.

## 7. Training candidate models

- **Logistic regression:** learns one weight per feature per class. It's fast, and its weights can be inspected.
- **Random forest:** 300 decision trees, each trained on a random sample of the data, voting together. It captures non-linear patterns ("long *and* similar").

**Hyperparameters** are settings chosen before training (like tree depth). `GridSearchCV` tries every combination listed in `model_specs()` and keeps the best cross-validation score.

**Overfitting** is learning the training data's quirks instead of the general pattern: excellent training scores, poor scores on new data. Limits like `max_depth=12` and `min_samples_leaf=5` (chosen by the search) reduce it, and grouped cross-validation detects it. **Generalisation** is the opposite: doing well on new data.

## 8. Evaluating predictions

For one class, say `correct`:

- **Precision:** of the answers the model *called* correct, how many really were? (Low precision means many false alarms.)
- **Recall:** of the answers that *really were* correct, how many did the model find? (Low recall means many misses.)
- **F1-score:** the harmonic mean of the two, which is high only when both are high.
- **Macro-F1:** the average of F1 over the three classes, each counting equally. Our main metric.
- **Accuracy:** the share of all predictions that were right. It can mislead under imbalance, so it's reported but not used for decisions.
- **Confusion matrix:** a table of true versus predicted class, showing *which* mistakes happen.

For regression-style comparisons (Mohler), two other metrics are common:

- **MAE** (mean absolute error): the average size of the error, in the score's own units.
- **RMSE** (root mean squared error): like MAE, but punishes big errors more.

We report **Spearman's ρ** instead (rank correlation, from −1 to 1). Our model outputs a 0–1 estimate, not a 0–5 grade, so only the *ordering* is comparable.

## 9. Selecting the model

The candidate with the best **cross-validation** macro-F1 is selected. Here, that was the random forest (0.541 vs 0.520). Only then are the test splits evaluated, once, and the selected model must beat both baselines on the unseen-questions test to be accepted (it scored 0.528 vs 0.409). Choosing the model by its *test* score would turn the test set into a training aid and make the reported number untrustworthy.

## 10. Saving the artifact

An accepted model is saved to `backend/ml/artifacts/answer_correctness/<date>-<model>/`:

| File | Contents |
|---|---|
| `model.joblib` | the fitted pipeline: feature extractor (with its TF-IDF vocabulary) + classifier (12.5 MB) |
| `model_card.json` | what it is, the data and checksums, settings, all results, library versions, licence, intended use and misuse |
| `metrics.json` | the raw evaluation numbers quoted in the docs |

The `CURRENT` file names the version the backend loads. A **model artifact** is this saved, ready-to-use result of training.

## 11. Loading the artifact in FastAPI

[`app/ml/inference.py`](../backend/app/ml/inference.py), `AnswerCorrectnessService.load()`:

1. Reads `CURRENT`, or the `MODEL_VERSION` environment variable.
2. Refuses folders outside the artifacts directory.
3. Checks that the model card's feature list matches the code, and that its scikit-learn version matches the installed one.
4. Loads `model.joblib` and makes one test prediction.

This runs **once at start-up** ([`main.py`](../backend/app/main.py), in `lifespan`), not per request. Any failure switches to the labelled fallback and is logged. `GET /api/health/ready` reports `ml_model.status` (`loaded` or `fallback`).

> **Security:** joblib/pickle files can execute code when loaded. That's why only files from the repository's own artifacts folder are ever loaded, and users can never upload a model.

## 12. Running inference

**Inference** means using a trained model to make predictions:

```python
service.predict(question, reference_answer, answer)
# -> CorrectnessPrediction(label="correct", expected_correctness=0.68,
#                          probabilities={...}, method="ml_prediction",
#                          model_version="20261016-random_forest")
```

The `method` field is either `ml_prediction` or `heuristic_fallback`, so nothing can display a heuristic as if it came from the model. Phase 5 connects this to interview answers.

## 13. Reproducing the experiment

Run steps 1, 2 and 7 again (or follow [Tutorial 06](tutorials/06-training-and-evaluating-a-model.md)). Everything that affects the result is pinned: data checksums, code (record the commit with `GIT_COMMIT`), random seed 42, the embedding model revision, and library versions (in `requirements*.txt` and the model card). On 2026-10-16, two runs from scratch produced identical `metrics.json` files.
