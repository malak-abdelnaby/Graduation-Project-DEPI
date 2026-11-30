"""Steps 3–6: train, compare, evaluate once on the held-out tests, and export the model.

    docker compose --profile ml run --rm ml python -m ml.train

What happens (docs/ML_METHODOLOGY.md explains why):
1. Load SemEval-2013 Task 7. Train on the official training split only.
2. Compare four models with 5-fold cross-validation **grouped by question**, so a question's
   answers are never in both the training and validation part of a fold:
     majority         always predicts the most common class         (baseline)
     tfidf_threshold  thresholds on one lexical similarity feature  (baseline)
     logistic_regression, random_forest  on all features           (candidates)
   Each candidate's settings are tuned on the cross-validation score (macro-F1).
3. Pick the candidate with the best cross-validation macro-F1.
4. Evaluate every model ONCE on the official test splits. The test sets are never used
   for any choice above.
5. Transfer check on Mohler 2011 (computer science answers, graded 0–5): Spearman
   correlation between the predicted expected correctness and the human scores.
6. Accept the model only if it beats BOTH baselines on the unseen-questions test.
   Accepted models are exported to ml/artifacts/answer_correctness/<version>/.
"""

import json
import os
import platform
import time
from datetime import UTC, datetime
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from scipy.stats import spearmanr
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from app.ml.embeddings import embed, embedding_model_id
from app.ml.features import FEATURE_NAMES, AnswerPair, PairFeatureExtractor
from app.ml.labels import LABEL_VALUE, LABELS, SEMEVAL_5WAY_TO_3
from ml.config import ARTIFACTS_DIR, CV_FOLDS, MOHLER, RANDOM_SEED, REPORTS_DIR, SEMEVAL
from ml.datasets import load_mohler, load_semeval

BASELINES = ("majority", "tfidf_threshold")
CANDIDATES = ("logistic_regression", "random_forest")
TEST_SPLITS = ("test-unseen-answers", "test-unseen-questions", "test-unseen-domains")


def model_specs() -> dict[str, tuple[Pipeline, list[dict[str, list[Any]]]]]:
    lexical = ("tfidf_cosine",)
    return {
        "majority": (
            Pipeline(
                [
                    ("features", PairFeatureExtractor(lexical)),
                    ("clf", DummyClassifier(strategy="most_frequent")),
                ]
            ),
            [{}],
        ),
        "tfidf_threshold": (
            # A depth-2 tree on one feature = two learned thresholds, one per class boundary.
            Pipeline(
                [
                    ("features", PairFeatureExtractor(lexical)),
                    ("clf", DecisionTreeClassifier(max_depth=2, random_state=RANDOM_SEED)),
                ]
            ),
            [{}],
        ),
        "logistic_regression": (
            Pipeline(
                [
                    ("features", PairFeatureExtractor()),
                    ("scale", StandardScaler()),
                    ("clf", LogisticRegression(max_iter=5000, random_state=RANDOM_SEED)),
                ]
            ),
            [{"clf__C": [0.1, 1.0, 10.0], "clf__class_weight": [None, "balanced"]}],
        ),
        "random_forest": (
            Pipeline(
                [
                    ("features", PairFeatureExtractor()),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=300, n_jobs=-1, random_state=RANDOM_SEED
                        ),
                    ),
                ]
            ),
            [
                {
                    "clf__max_depth": [None, 12],
                    "clf__min_samples_leaf": [1, 5],
                    "clf__class_weight": [None, "balanced_subsample"],
                }
            ],
        ),
    }


def to_pairs(df: pd.DataFrame) -> list[AnswerPair]:
    return [
        AnswerPair(q, tuple(r), a)
        for q, r, a in zip(df["question"], df["references"], df["answer"], strict=True)
    ]


def metrics(y_true: list[str], y_pred: list[str]) -> dict[str, Any]:
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=list(LABELS), zero_division=0
    )
    return {
        "n": len(y_true),
        "macro_f1": round(
            float(f1_score(y_true, y_pred, labels=list(LABELS), average="macro", zero_division=0)),
            4,
        ),
        "weighted_f1": round(
            float(
                f1_score(y_true, y_pred, labels=list(LABELS), average="weighted", zero_division=0)
            ),
            4,
        ),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "per_class": {
            label: {
                "precision": round(float(p), 4),
                "recall": round(float(r), 4),
                "f1": round(float(f), 4),
                "support": int(s),
            }
            for label, p, r, f, s in zip(LABELS, precision, recall, f1, support, strict=True)
        },
        "confusion_matrix": {
            "labels": list(LABELS),
            "rows_true_cols_pred": confusion_matrix(y_true, y_pred, labels=list(LABELS)).tolist(),
        },
    }


def expected_correctness(model: Pipeline, pairs: list[AnswerPair]) -> np.ndarray:
    proba = model.predict_proba(pairs)
    values = np.array([LABEL_VALUE[c] for c in model.classes_])
    return proba @ values


def library_versions() -> dict[str, str]:
    import scipy
    import sentence_transformers
    import torch

    return {
        "python": platform.python_version(),
        "scikit-learn": sklearn.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "pandas": pd.__version__,
        "torch": torch.__version__,
        "sentence-transformers": sentence_transformers.__version__,
    }


def main() -> None:
    started = time.time()
    semeval, mohler = load_semeval(), load_mohler()
    train = semeval[semeval["split"] == "train"].reset_index(drop=True)
    print(f"Training answers: {len(train)} from {train['question_id'].nunique()} questions")

    # Compute every embedding once up front (they're cached and reused everywhere).
    texts = pd.concat(
        [
            semeval["question"],
            semeval["answer"],
            semeval["references"].explode(),
            mohler["question"],
            mohler["reference"],
            mohler["answer"],
        ]
    )
    unique = list(dict.fromkeys(texts.astype(str)))
    t0 = time.time()
    embed(unique)
    print(f"Embedded {len(unique)} texts in {time.time() - t0:.0f}s ({embedding_model_id()})")

    x_train, y_train = to_pairs(train), train["label"].tolist()
    groups = train["question_id"].tolist()
    cv = GroupKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_SEED)

    fitted: dict[str, Pipeline] = {}
    cv_results: dict[str, Any] = {}
    for name, (pipeline, grid) in model_specs().items():
        t0 = time.time()
        search = GridSearchCV(pipeline, grid, cv=cv, scoring="f1_macro", n_jobs=1, refit=True)
        search.fit(x_train, y_train, groups=groups)
        best = search.best_index_
        cv_results[name] = {
            "cv_macro_f1_mean": round(float(search.cv_results_["mean_test_score"][best]), 4),
            "cv_macro_f1_std": round(float(search.cv_results_["std_test_score"][best]), 4),
            "best_params": {k: v for k, v in search.best_params_.items()},
            "configurations_tried": len(search.cv_results_["params"]),
        }
        fitted[name] = search.best_estimator_
        print(
            f"  {name:20s} CV macro-F1 {cv_results[name]['cv_macro_f1_mean']:.3f} "
            f"± {cv_results[name]['cv_macro_f1_std']:.3f}  ({time.time() - t0:.0f}s) "
            f"{cv_results[name]['best_params']}"
        )

    selected = max(CANDIDATES, key=lambda n: cv_results[n]["cv_macro_f1_mean"])
    print(f"Selected by cross-validation: {selected}")

    # ---- the one and only evaluation on the held-out test sets ----
    test_results: dict[str, Any] = {name: {} for name in fitted}
    for split in TEST_SPLITS:
        part = semeval[semeval["split"] == split]
        for corpus in sorted(part["corpus"].unique()):
            subset = part[part["corpus"] == corpus]
            for name, model in fitted.items():
                test_results[name][f"{corpus}/{split}"] = metrics(
                    subset["label"].tolist(), list(model.predict(to_pairs(subset)))
                )
        if split == "test-unseen-questions":  # both corpora together: the acceptance metric
            for name, model in fitted.items():
                test_results[name]["combined/test-unseen-questions"] = metrics(
                    part["label"].tolist(), list(model.predict(to_pairs(part)))
                )

    # ---- transfer to computer-science answers (Mohler) ----
    mohler_pairs = [
        AnswerPair(q, (r,), a)
        for q, r, a in zip(mohler["question"], mohler["reference"], mohler["answer"], strict=True)
    ]
    transfer: dict[str, Any] = {}
    for name in ("tfidf_threshold", *CANDIDATES):
        rho, _ = spearmanr(expected_correctness(fitted[name], mohler_pairs), mohler["score_avg"])
        transfer[name] = round(float(rho), 4)
    raw = PairFeatureExtractor().fit(mohler_pairs).transform(mohler_pairs)
    for feature in ("tfidf_cosine", "embed_cosine_ref"):
        rho, _ = spearmanr(raw[:, FEATURE_NAMES.index(feature)], mohler["score_avg"])
        transfer[f"raw_feature:{feature}"] = round(float(rho), 4)
    g_rho, _ = spearmanr(mohler["score_grader1"], mohler["score_grader2"])
    transfer["human_inter_grader"] = round(float(g_rho), 4)

    acceptance_key = "combined/test-unseen-questions"
    chosen_f1 = test_results[selected][acceptance_key]["macro_f1"]
    baseline_f1 = max(test_results[b][acceptance_key]["macro_f1"] for b in BASELINES)
    accepted = chosen_f1 > baseline_f1

    importances: dict[str, float] = {}
    clf = fitted[selected].named_steps["clf"]
    if hasattr(clf, "feature_importances_"):
        importances = dict(zip(FEATURE_NAMES, map(float, clf.feature_importances_), strict=True))
    elif hasattr(clf, "coef_"):  # mean absolute standardised coefficient across classes
        importances = dict(
            zip(FEATURE_NAMES, map(float, np.abs(clf.coef_).mean(axis=0)), strict=True)
        )

    created = datetime.now(UTC)
    version = f"{created:%Y%m%d}-{selected}"
    report: dict[str, Any] = {
        "version": version,
        "created_at": created.isoformat(timespec="seconds"),
        "git_commit": os.environ.get("GIT_COMMIT", "unknown"),
        "task": "3-class correctness of an answer compared with a reference answer",
        "labels": list(LABELS),
        "label_mapping_from_semeval_5way": SEMEVAL_5WAY_TO_3,
        "features": list(FEATURE_NAMES),
        "embedding_model": embedding_model_id(),
        "training_data": {
            "dataset": SEMEVAL.name,
            "sha256": SEMEVAL.sha256,
            "licence": SEMEVAL.licence,
            "citation": SEMEVAL.citation,
            "split": "train (beetle + sciEntsBank)",
            "answers": len(train),
            "questions": int(train["question_id"].nunique()),
            "label_counts": train["label"].value_counts().to_dict(),
        },
        "transfer_data": {
            "dataset": MOHLER.name,
            "sha256": MOHLER.sha256,
            "licence": MOHLER.licence,
            "citation": MOHLER.citation,
            "answers": len(mohler),
        },
        "cross_validation": {
            "scheme": f"GroupKFold({CV_FOLDS}) by question, shuffled, seed {RANDOM_SEED}",
            "scoring": "macro-F1",
            "results": cv_results,
        },
        "selected_model": selected,
        "selected_params": cv_results[selected]["best_params"],
        "feature_importance": {
            k: round(v, 4) for k, v in sorted(importances.items(), key=lambda kv: -kv[1])
        },
        "test_results": test_results,
        "mohler_transfer_spearman": transfer,
        "acceptance": {
            "rule": "selected model macro-F1 > both baselines on combined unseen-questions test",
            "selected_macro_f1": chosen_f1,
            "best_baseline_macro_f1": baseline_f1,
            "accepted": accepted,
        },
        "random_seed": RANDOM_SEED,
        "libraries": library_versions(),
        "runtime_seconds": round(time.time() - started),
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "last_training_run.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("acceptance", "mohler_transfer_spearman")}, indent=2))

    if not accepted:
        print(
            "✗ Not accepted: the model does not beat the baselines. No artifact exported; "
            "the app keeps using the labelled heuristic fallback."
        )
        return

    out = ARTIFACTS_DIR / version
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(fitted[selected], out / "model.joblib", compress=3)
    card = {
        **report,
        "artifact_licence": "CC BY-SA 3.0 (trained on CC BY-SA data; see "
        "docs/DATASET_FEASIBILITY.md section 4)",
        "intended_use": "Practice feedback in Intervo: how closely a technical answer "
        "matches a curated reference answer. Not for hiring decisions.",
        "not_for": [
            "behavioural answers",
            "questions without a reference answer",
            "judging communication, seniority or overall interview performance",
        ],
    }
    (out / "model_card.json").write_text(json.dumps(card, indent=2))
    (out / "metrics.json").write_text(
        json.dumps(
            {
                "cross_validation": cv_results,
                "test_results": test_results,
                "mohler_transfer_spearman": transfer,
                "acceptance": report["acceptance"],
            },
            indent=2,
        )
    )
    (ARTIFACTS_DIR / "CURRENT").write_text(version + "\n")
    print(f"✓ Accepted. Exported {out} and set it as CURRENT.")


if __name__ == "__main__":
    main()
