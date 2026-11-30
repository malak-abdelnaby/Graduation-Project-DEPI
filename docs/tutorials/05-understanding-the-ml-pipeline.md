# Tutorial 05: Understanding the ML pipeline

## Learning objectives

- Explain what Intervo's model predicts, and what it doesn't.
- Follow the data from a downloaded zip file to a prediction inside the running app.
- Read a model card and a metrics file, and say whether a model is trustworthy.

## Prerequisites

- Intervo running ([Tutorial 01](01-first-time-setup.md)).
- [NLP_GUIDE.md](../NLP_GUIDE.md) sections 3–4 read (TF-IDF, embeddings).
- No ML background needed: terms are explained as they come up, and in [ML_PIPELINE_GUIDE.md](../ML_PIPELINE_GUIDE.md).

## Relevant files

| Stage | File |
|---|---|
| Settings, URLs, checksums | [`backend/ml/config.py`](../../backend/ml/config.py) |
| Download | [`backend/ml/download_data.py`](../../backend/ml/download_data.py) |
| Parse | [`backend/ml/datasets.py`](../../backend/ml/datasets.py) |
| Validate | [`backend/ml/validate_data.py`](../../backend/ml/validate_data.py) → [`reports/data_validation.md`](../../backend/ml/reports/data_validation.md) |
| Features (shared!) | [`backend/app/ml/features.py`](../../backend/app/ml/features.py) |
| Train and evaluate | [`backend/ml/train.py`](../../backend/ml/train.py) |
| Result | `backend/ml/artifacts/answer_correctness/<version>/` |
| Use at runtime | [`backend/app/ml/inference.py`](../../backend/app/ml/inference.py) |

## The question the model answers

> *Given an interview question, a reference answer and a candidate's answer: is the answer **correct**, **partial** or **incorrect** compared with the reference?*

That's all. It does **not** judge communication, confidence, seniority or "hireability", and it's only used for technical questions that have a curated reference answer. Why so narrow? Because that's the only thing we have trustworthy human labels for ([DATASET_FEASIBILITY.md](../DATASET_FEASIBILITY.md)).

## Steps

### 1. Look at the training data's shape

Open [`backend/ml/reports/data_validation.md`](../../backend/ml/reports/data_validation.md). Notice:

- The **train** split, and three kinds of **test** split: *unseen answers* (new answers to questions seen in training), *unseen questions*, and *unseen domains* (a whole new subject).
- "Questions shared between train and unseen-questions test: 0". This is the check that makes the unseen-questions score honest.

**Which test matters for Intervo?** In an interview, every question is new to the model, so *unseen questions* is the realistic test. The *unseen answers* score will be the highest of the three, and it is the least relevant.

### 2. Follow one example through `features.py`

A training example is an `AnswerPair(question, references, answer)` plus a label. `PairFeatureExtractor.transform` turns each pair into 10 numbers (listed at the top of `features.py`). Run the example in [NLP_GUIDE §6](../NLP_GUIDE.md#6-try-it-yourself) to see them.

The **same file** is imported by the training script *and* by the running backend. If they used different code, the model would see different numbers in production than in training, a silent bug called **training–serving skew**. The backend also refuses to load a model whose `features` list differs from the code (`AnswerCorrectnessService.load`).

### 3. Read how models are compared

In `train.py`, `model_specs()` defines four models:

| Model | Role | Idea |
|---|---|---|
| `majority` | baseline | always predict the most common label |
| `tfidf_threshold` | baseline | two learned thresholds on one similarity number |
| `logistic_regression` | candidate | a weighted sum of all features |
| `random_forest` | candidate | many decision trees voting |

A candidate only counts as "learning something" if it **beats both baselines**. A model that can't beat "always say correct" is useless, however complex it is.

Model choice uses **5-fold cross-validation grouped by question** (`GroupKFold`): all answers to one question stay on the same side of each split, which mimics "new question" conditions inside the training data.

### 4. Read the result

Open the current model's folder (its name is in `backend/ml/artifacts/answer_correctness/CURRENT`) and look at `metrics.json`:

1. `cross_validation`: the scores used to *choose* the model.
2. `test_results`: the scores on data that played no part in any choice. Find `combined/test-unseen-questions` and compare the selected model's `macro_f1` with both baselines.
3. `acceptance`: the rule and whether it passed.
4. `mohler_transfer_spearman`: how well the model's opinion correlates with human grades on *computer-science* answers it was never trained on. Compare it with `human_inter_grader`: two humans don't agree perfectly either.

Then open `model_card.json` for everything else: data checksums, library versions, feature importance, intended use, and what it must **not** be used for.

### 5. See the model in the running app

```bash
curl http://localhost:3000/api/health/ready
```

`ml_model` shows `"status":"loaded"` and the version. If the artifact were missing or broken, it would say `"fallback"`, and every prediction would be labelled `heuristic_fallback`: never passed off as ML.

Ask the service directly:

```bash
docker compose exec backend python -c "
from app.ml.inference import get_correctness_service
s = get_correctness_service()
q = 'What is the difference between an array and a hash map?'
ref = 'An array stores elements in order and gives O(1) access by index but O(n) search. A hash map stores key-value pairs and finds a key in O(1) on average using a hash function.'
for a in ['A hash map looks things up by key in constant time on average, an array is ordered and accessed by index.', 'An array is a kind of database.']:
    p = s.predict(q, ref, a); print(p.label, p.expected_correctness, p.probabilities, p.method, p.model_version)
"
```

## Expected behaviour

Real output (2026-10-16, model `20261016-random_forest`):

```
correct 0.6816 {'incorrect': 0.1031, 'partial': 0.4305, 'correct': 0.4664} ml_prediction 20261016-random_forest
incorrect 0.3274 {'incorrect': 0.4949, 'partial': 0.3554, 'correct': 0.1497} ml_prediction 20261016-random_forest
```

The good answer is labelled `correct`, but look at the probabilities: `correct` 0.47 vs `partial` 0.43 is a close call. That's typical of this model (see the per-class results in [ML_METHODOLOGY.md](../ML_METHODOLOGY.md)), and it's why Intervo will show these numbers as an estimate, never as a grade.

## Troubleshooting

- **`fallback` in health:** look for "ML model could not be loaded" in `docker compose logs backend`. The usual causes are a scikit-learn version change without retraining, or features changed without retraining.
- **Very different numbers than expected:** remember that the training data is school science. See the limitations in [ML_METHODOLOGY.md](../ML_METHODOLOGY.md).

## Exercise

Write three answers to the array/hash-map question that you'd grade correct, partial and incorrect. Does the model agree? Find one where it's wrong, and use the features (NLP_GUIDE §6) to explain why.

## Verify completion

Without looking, you can say which test split decides acceptance and why, and what "grouped" means in grouped cross-validation.
