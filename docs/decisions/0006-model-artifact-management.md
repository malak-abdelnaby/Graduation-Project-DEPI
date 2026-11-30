# 0006. Versioned model artifacts with a model card and a labelled fallback

- **Status:** Accepted
- **Date:** 2026-10-16

## Context
The backend needs the trained model to start. Training needs internet access (to download datasets) and a few minutes of CPU time. A fresh `docker compose up` should work without running training first.

## Options considered
1. **Train inside `docker compose up`.** Slow first start, needs internet, and fails if the dataset hosts are down.
2. **Download the artifact from a release URL at start-up.** Needs hosting and internet.
3. **Commit the small exported artifact to the repo**, versioned, with a model card, and fully reproducible from the training scripts.

## Decision
Option 3, plus a clearly labelled fallback.

- Artifact layout: `ml/artifacts/answer_correctness/<version>/`
  - `model.joblib` (the scikit-learn pipeline, expected to be a few MB)
  - `model_card.json`: version, training date, git commit, dataset names and SHA-256 hashes, feature list, embedding model and revision, CV metrics, test metrics, label mapping, licence (CC BY-SA 3.0, see feasibility report §4)
  - `metrics.json`: the raw evaluation output that the docs quote
- `ml/artifacts/answer_correctness/CURRENT` names the version the backend loads (overridable with `MODEL_VERSION`).
- `ml/scripts/train.py` regenerates an artifact from scratch, and `docs/tutorials/06-...` walks through it.
- If no valid artifact is found, or it fails its load-time check (feature list mismatch, unreadable file), the backend **does not crash**. Answer evaluation uses the deterministic heuristic, and the result is stored with `method="heuristic_fallback"`. The UI shows "Heuristic estimate: no trained model loaded". **The fallback is never presented as ML.**
- The health endpoint reports which model version, if any, is loaded.

## Consequences
- `docker compose up` works offline on a fresh clone.
- Joblib/pickle files can execute code when loaded, so **we only load artifacts from our own repo path**. The app never accepts uploaded model files. This is documented in `SECURITY_AND_PRIVACY.md`.
- scikit-learn versions must match between training and runtime. The version is pinned in both places, and the model card records it.

## Amendment (Phase 4, 2026-10-16): location

The training code and artifacts live under **`backend/ml/`** (`backend/ml/artifacts/answer_correctness/<version>/`), not at the repository root as first written. Reason: the backend Docker image is built from the `backend/` folder and can only copy files inside it. Training also imports the feature code from `backend/app/ml/features.py`, so keeping both in one Python project avoids two copies of the feature code. The training script is `backend/ml/train.py` (run as `python -m ml.train`), not `ml/scripts/train.py`, and [Tutorial 06](../tutorials/06-training-and-evaluating-a-model.md) walks through it. The UI labels the fallback "Heuristic estimate" with the explanation "No trained model was available; a simple word-overlap rule was used." Nothing else in this decision changed.
