"""ML building blocks: features, leakage safety, dataset parsing, inference and fallback.

These tests use the real embedding model (it's baked into the test image) but never the
downloaded datasets: dataset parsing is tested on tiny archives built here.
"""

import io
import json
import zipfile
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.ml.features import FEATURE_NAMES, AnswerPair, PairFeatureExtractor, content_words
from app.ml.inference import AnswerCorrectnessService, heuristic_prediction
from app.ml.labels import LABELS, SEMEVAL_5WAY_TO_3

Q = "Why does the bulb not light when the switch is open?"
REF = ("The circuit is not closed, so no current flows through the bulb.",)


def test_label_mapping_covers_all_semeval_labels() -> None:
    assert set(SEMEVAL_5WAY_TO_3) == {
        "correct",
        "partially_correct_incomplete",
        "contradictory",
        "irrelevant",
        "non_domain",
    }
    assert set(SEMEVAL_5WAY_TO_3.values()) == set(LABELS)


def test_features_are_finite_and_ordered() -> None:
    pairs = [
        AnswerPair(Q, REF, "Because the circuit is open and current cannot flow."),
        AnswerPair(Q, REF, "Bananas are yellow."),
        AnswerPair(Q, REF, ""),
    ]
    matrix = PairFeatureExtractor().fit(pairs).transform(pairs)
    assert matrix.shape == (3, len(FEATURE_NAMES))
    assert np.isfinite(matrix).all()
    good, unrelated = matrix[0], matrix[1]
    for name in ("tfidf_cosine", "embed_cosine_ref", "ref_token_recall"):
        i = FEATURE_NAMES.index(name)
        assert good[i] > unrelated[i], name


def test_semantic_similarity_sees_meaning_beyond_shared_words() -> None:
    # Neither answer shares a content word with the reference ("circuit", "closed",
    # "current", "flows", "bulb"), but embeddings recognise the paraphrase.
    pairs = [
        AnswerPair(Q, REF, "No electricity moves because the path is incomplete."),
        AnswerPair(Q, REF, "I like playing football on weekends."),
    ]
    extractor = PairFeatureExtractor(("ref_token_recall", "embed_cosine_ref")).fit(pairs)
    matrix = extractor.transform(pairs)
    assert matrix[0, 0] == matrix[1, 0] == pytest.approx(0.0)
    assert matrix[0, 1] > matrix[1, 1] + 0.1
    # Note (found while writing this test): embeddings also reward answers that are merely
    # on-topic. "The bulb is made of glass" scores higher than a correct paraphrase, which
    # is why the model combines several features instead of trusting similarity alone.


def test_tfidf_vocabulary_comes_from_training_data_only() -> None:
    """Fitting on one set and transforming another must not change what was learned."""
    train = [AnswerPair(Q, REF, "current flows in a closed circuit")]
    extractor = PairFeatureExtractor(("tfidf_cosine",)).fit(train)
    vocabulary = dict(extractor.vectorizer_.vocabulary_)
    extractor.transform([AnswerPair(Q, ("zebra quantum",), "zebra quantum")])
    assert extractor.vectorizer_.vocabulary_ == vocabulary
    assert "zebra" not in vocabulary


def test_content_words_drop_stopwords_and_stem() -> None:
    words = content_words("The wires are connected to the batteries")
    assert words == {"wire", "connect", "battery"}


def test_heuristic_fallback_is_labelled_as_such() -> None:
    weak = heuristic_prediction(AnswerPair(Q, REF, "No idea."))
    strong = heuristic_prediction(
        AnswerPair(Q, REF, "The circuit is not closed so current cannot flow through the bulb.")
    )
    assert weak.method == strong.method == "heuristic_fallback"
    assert weak.probabilities is None
    assert weak.label == "incorrect" and strong.label == "correct"


def test_service_without_artifact_falls_back(tmp_path: Path) -> None:
    service = AnswerCorrectnessService(artifacts_dir=tmp_path)
    service.load()
    assert service.status()["status"] == "fallback"
    assert service.predict(Q, REF[0], "No idea.").method == "heuristic_fallback"


def _write_artifact(folder: Path, card_overrides: dict[str, object]) -> None:
    import sklearn

    pairs = [
        AnswerPair(Q, REF, t)
        for t in ("circuit not closed no current", "bananas", "the switch is open", "glass")
    ]
    model = Pipeline([("features", PairFeatureExtractor()), ("clf", LogisticRegression())]).fit(
        pairs, ["correct", "incorrect", "partial", "incorrect"]
    )
    version = folder / "test-version"
    version.mkdir(parents=True)
    joblib.dump(model, version / "model.joblib")
    card = {"features": list(FEATURE_NAMES), "libraries": {"scikit-learn": sklearn.__version__}}
    card.update(card_overrides)
    (version / "model_card.json").write_text(json.dumps(card))
    (folder / "CURRENT").write_text("test-version\n")


def test_service_loads_artifact_and_returns_probabilities(tmp_path: Path) -> None:
    _write_artifact(tmp_path, {})
    service = AnswerCorrectnessService(artifacts_dir=tmp_path)
    prediction = service.predict(Q, REF[0], "The circuit is not closed.")
    assert service.status() == {"status": "loaded", "version": "test-version"}
    assert prediction.method == "ml_prediction"
    assert prediction.probabilities is not None
    assert sum(prediction.probabilities.values()) == pytest.approx(1.0, abs=1e-3)
    assert 0.0 <= prediction.expected_correctness <= 1.0


def test_service_refuses_artifact_with_different_features(tmp_path: Path) -> None:
    _write_artifact(tmp_path, {"features": ["something_else"]})
    service = AnswerCorrectnessService(artifacts_dir=tmp_path)
    service.load()
    assert service.status()["status"] == "fallback"
    assert "feature list" in service.status()["reason"]


def test_semeval_parser_reads_core_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ml import config, datasets

    xml = (
        '<question id="Q1" module="M"><questionText>Why?</questionText>'
        "<referenceAnswers><referenceAnswer id='r1'>Because.</referenceAnswer></referenceAnswers>"
        "<studentAnswers>"
        '<studentAnswer id="a1" accuracy="correct">Because!</studentAnswer>'
        '<studentAnswer id="a2" accuracy="non_domain">Hi</studentAnswer>'
        "</studentAnswers></question>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("beetle/train/Core/Q1.xml", xml)
        archive.writestr("beetle/train/Extra/ignored.xml", xml)
    (tmp_path / config.SEMEVAL.filename).write_bytes(buffer.getvalue())
    monkeypatch.setattr(datasets, "RAW_DIR", tmp_path)

    df = datasets.load_semeval()
    assert len(df) == 2
    assert df["label"].tolist() == ["correct", "incorrect"]
    assert df["question_id"].iloc[0] == "beetle:Q1"
    assert df["references"].iloc[0] == ("Because.",)
