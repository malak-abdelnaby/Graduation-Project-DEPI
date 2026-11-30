"""Runtime use of the trained answer-correctness model.

See docs/decisions/0006-model-artifact-management.md.

- The model is loaded ONCE when the backend starts, never per request.
- Only artifacts inside the repository folder ml/artifacts/answer_correctness/ are ever
  loaded. joblib files can run code when loaded, so a model is never accepted from a user.
- If no valid model can be loaded, predictions come from a simple, clearly labelled
  heuristic instead. Results always say which one produced them (`method`), so a
  heuristic is never presented as machine learning.
"""

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import sklearn

from app.core.config import get_settings
from app.ml.features import FEATURE_NAMES, AnswerPair, PairFeatureExtractor
from app.ml.labels import LABEL_VALUE, LABELS

logger = logging.getLogger(__name__)

ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "ml" / "artifacts" / "answer_correctness"
FALLBACK_VERSION = "heuristic-v1"


@dataclass(frozen=True)
class CorrectnessPrediction:
    label: Literal["incorrect", "partial", "correct"]
    # 0 = incorrect, 0.5 = partial, 1 = correct, weighted by the class probabilities.
    expected_correctness: float
    probabilities: dict[str, float] | None  # None for the heuristic (it has none)
    method: Literal["ml_prediction", "heuristic_fallback"]
    model_version: str


@dataclass
class _LoadedModel:
    version: str
    pipeline: Any
    card: dict[str, Any]


class AnswerCorrectnessService:
    def __init__(self, artifacts_dir: Path = ARTIFACTS_DIR) -> None:
        self.artifacts_dir = artifacts_dir
        self._model: _LoadedModel | None = None
        self._load_error: str | None = None
        self._lock = threading.Lock()
        self._loaded = False

    # ---- loading ----

    def _resolve_version(self) -> str | None:
        configured = get_settings().model_version.strip()
        if configured:
            return configured
        current = self.artifacts_dir / "CURRENT"
        return current.read_text().strip() if current.exists() else None

    def load(self) -> None:
        """Load the model named in CURRENT (or MODEL_VERSION). Safe to call more than once."""
        with self._lock:
            if self._loaded:
                return
            self._loaded = True
            version = self._resolve_version()
            if not version:
                self._load_error = "no model artifact found"
                logger.warning("ML model not available; using heuristic fallback")
                return
            folder = (self.artifacts_dir / version).resolve()
            try:
                if not folder.is_relative_to(self.artifacts_dir.resolve()):
                    raise ValueError("model version points outside the artifacts folder")
                card = json.loads((folder / "model_card.json").read_text())
                if tuple(card["features"]) != FEATURE_NAMES:
                    raise ValueError("feature list differs from the code; retrain the model")
                trained_with = card["libraries"]["scikit-learn"]
                if trained_with != sklearn.__version__:
                    raise ValueError(
                        f"trained with scikit-learn {trained_with}, running {sklearn.__version__}"
                    )
                import joblib

                pipeline = joblib.load(folder / "model.joblib")
                # Smoke test: one prediction proves the model and embeddings both work.
                pipeline.predict_proba([AnswerPair("What is 1+1?", ("Two.",), "It is two.")])
                self._model = _LoadedModel(version=version, pipeline=pipeline, card=card)
                logger.info("ML model loaded", extra={"fields": {"version": version}})
            except Exception as exc:  # noqa: BLE001 - any problem means: use the fallback
                self._load_error = f"{type(exc).__name__}: {exc}"
                logger.error(
                    "ML model could not be loaded; using heuristic fallback",
                    extra={"fields": {"version": version, "error": self._load_error}},
                )

    def status(self) -> dict[str, Any]:
        if self._model:
            return {"status": "loaded", "version": self._model.version}
        return {"status": "fallback", "version": FALLBACK_VERSION, "reason": self._load_error}

    # ---- predicting ----

    def predict(self, question: str, reference_answer: str, answer: str) -> CorrectnessPrediction:
        self.load()
        pair = AnswerPair(question, (reference_answer,), answer)
        if self._model is None:
            return heuristic_prediction(pair)
        proba = self._model.pipeline.predict_proba([pair])[0]
        classes = list(self._model.pipeline.classes_)
        probabilities = {label: round(float(proba[classes.index(label)]), 4) for label in LABELS}
        label = max(probabilities, key=lambda k: probabilities[k])
        expected = sum(probabilities[k] * LABEL_VALUE[k] for k in LABELS)
        return CorrectnessPrediction(
            label=label,  # type: ignore[arg-type]
            expected_correctness=round(expected, 4),
            probabilities=probabilities,
            method="ml_prediction",
            model_version=self._model.version,
        )


def heuristic_prediction(pair: AnswerPair) -> CorrectnessPrediction:
    """Fallback when no trained model is available: fixed thresholds on word overlap.

    ref_token_recall is the share of the reference answer's content words that appear in
    the answer. The thresholds are a simple rule chosen by hand, NOT learned or validated,
    which is exactly why results from this function are labelled `heuristic_fallback`.
    """
    extractor = PairFeatureExtractor(("ref_token_recall",)).fit([pair])
    recall = float(extractor.transform([pair])[0, 0])
    label: Literal["incorrect", "partial", "correct"] = (
        "correct" if recall >= 0.6 else "partial" if recall >= 0.3 else "incorrect"
    )
    return CorrectnessPrediction(
        label=label,
        expected_correctness=LABEL_VALUE[label],
        probabilities=None,
        method="heuristic_fallback",
        model_version=FALLBACK_VERSION,
    )


_service = AnswerCorrectnessService()


def get_correctness_service() -> AnswerCorrectnessService:
    return _service
