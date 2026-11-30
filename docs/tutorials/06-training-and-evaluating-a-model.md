# Tutorial 06: Training and evaluating a model

## Learning objectives

- Run the full training pipeline yourself and get the same results.
- Change one thing (a feature or a model setting) and measure its effect honestly.
- Put a newly trained model into the running app, or roll it back.

## Prerequisites

- Intervo set up ([Tutorial 01](01-first-time-setup.md)), with about 4 GB of free disk for the ML image.
- [Tutorial 05](05-understanding-the-ml-pipeline.md) and [ML_PIPELINE_GUIDE.md](../ML_PIPELINE_GUIDE.md) read.
- Internet access for the first download.

## Relevant files

[`backend/ml/config.py`](../../backend/ml/config.py), [`backend/ml/train.py`](../../backend/ml/train.py), [`backend/app/ml/features.py`](../../backend/app/ml/features.py), and `backend/ml/artifacts/answer_correctness/`.

## Steps

### 1. Build the ML image

```bash
docker compose --profile ml build ml
```

This is the backend image plus pandas, about 2.7 GB. The first build downloads PyTorch (CPU-only) and the embedding model.

### 2. Get and check the data

```bash
docker compose --profile ml run --rm ml python -m ml.download_data
docker compose --profile ml run --rm ml python -m ml.validate_data
```

Expected output: two ✓ lines, then the validation report ending in `✓ Data validation passed`. If the Mohler download fails with `CERTIFICATE_VERIFY_FAILED`, follow the printed instructions (download in your browser, save to `backend/ml/data/raw/`) and run the command again.

### 3. Train

Record which code you're training (optional but good practice), then train. In Bash:

```bash
GIT_COMMIT=$(git rev-parse --short HEAD) docker compose --profile ml run --rm ml python -u -m ml.train
```

(In PowerShell: `$env:GIT_COMMIT = git rev-parse --short HEAD`, then `docker compose --profile ml run --rm ml python -u -m ml.train`.)

It takes about 6 minutes. Expected output (2026-10-16 run):

```
Training answers: 8910 from 182 questions
Embedded 17898 texts in 38s (sentence-transformers/all-MiniLM-L6-v2@1110a243…)
  majority             CV macro-F1 0.196 ± 0.017
  tfidf_threshold      CV macro-F1 0.390 ± 0.018
  logistic_regression  CV macro-F1 0.520 ± 0.018  {'clf__C': 0.1, 'clf__class_weight': 'balanced'}
  random_forest        CV macro-F1 0.541 ± 0.017  {'clf__class_weight': 'balanced_subsample', 'clf__max_depth': 12, 'clf__min_samples_leaf': 5}
Selected by cross-validation: random_forest
  "selected_macro_f1": 0.5284,
  "best_baseline_macro_f1": 0.4089,
  "accepted": true
✓ Accepted. Exported /app/ml/artifacts/answer_correctness/<date>-random_forest and set it as CURRENT.
```

(Timings and the date in the folder name will differ. The scores shouldn't.)

### 4. Check reproducibility

Compare your new `metrics.json` with the committed one:

```bash
git diff --stat backend/ml/artifacts/
```

If you trained on the same date as the committed model, `metrics.json` shows no changes, while `model.joblib` and `model_card.json` do (timestamps and pickle bytes). On another date, a new folder appears: compare its `metrics.json` with `20261016-random_forest/metrics.json` and the numbers should be identical.

### 5. Run an experiment (one change at a time)

Example: does `negation_mismatch` help? In `backend/app/ml/features.py`, remove `"negation_mismatch",` from `FEATURE_NAMES`, then retrain (step 3) and compare the cross-validation scores.

Rules for an honest experiment:

1. Decide using **cross-validation** numbers, not the test numbers.
2. Change **one** thing at a time.
3. Write the result and your reasoning in [ML_METHODOLOGY.md](../ML_METHODOLOGY.md), including changes that didn't help.

After changing `FEATURE_NAMES`, the backend refuses to load the old model ("feature list differs from the code") and uses the fallback until you train a new one. That safeguard is working as intended.

### 6. Use the new model in the app

The backend image includes whatever `CURRENT` points to:

```bash
docker compose up --build -d --wait
curl http://localhost:3000/api/health/ready
```

`ml_model.version` shows the new version. To **roll back** without rebuilding, set `MODEL_VERSION=20261016-random_forest` in `.env` and run `docker compose up -d` (the old folder must still be in the image). Or put the old version name back in `CURRENT` and rebuild.

### 7. Clean up your experiment

```bash
git checkout -- backend/app/ml/features.py backend/ml/artifacts/answer_correctness/CURRENT
git clean -n backend/ml/artifacts/   # preview, then use -f to delete new artifact folders
```

## Expected behaviour

The same data, code and seed give the same `metrics.json`. A model that doesn't beat both baselines is reported as "Not accepted", and no artifact is written.

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| `checksum mismatch` | The downloaded file differs from the pinned one. Don't override the check: find out why the source changed. |
| `database_url Field required` | You're running an old compose file. The `ml` service sets a placeholder `DATABASE_URL`. |
| Training is killed | Not enough memory for Docker. Give it at least 4 GB. |
| Backend shows `fallback` after retraining | The features changed, the scikit-learn version changed, or the image wasn't rebuilt. Check `docker compose logs backend`. |

## Exercise

Add a feature: the **number of digits and numbers** in the answer (do numbers matter for science answers?). Add it to `FEATURE_NAMES` and `transform`, retrain, and decide from the cross-validation score whether to keep it.

## Verify completion

Your retrained model's `combined/test-unseen-questions` macro-F1 matches ML_METHODOLOGY.md's 0.528, or you can explain exactly which change made it different.
