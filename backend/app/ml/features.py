"""Turn (question, reference answer(s), candidate answer) into numbers a model can learn from.

This module is shared by **training** (backend/ml/train.py) and **runtime inference**
(app/ml/inference.py). Sharing the exact same code is what keeps the features a model
sees in production identical to the ones it was trained on.

Every feature compares the candidate answer with the reference answer(s) or the question.
None of them uses an ID, a question number or anything else that would let a model
memorise particular questions: the model has to work on questions it has never seen.

Features (kind: meaning)

- tfidf_cosine (lexical): word-overlap similarity to the closest reference (TF-IDF)
- embed_cosine_ref (semantic): meaning similarity to the closest reference (MiniLM)
- embed_cosine_question (semantic): meaning similarity to the question itself
- ref_token_recall (lexical): share of the reference's content words found in the answer
- answer_token_precision (lexical): share of the answer's content words found in the reference
- new_info_recall (lexical): recall of reference words that are NOT already in the question
- question_token_share (lexical): share of the answer's words that just repeat the question
- log_answer_tokens (length): log(1 + number of words in the answer)
- length_ratio (length): answer length / reference length (capped at 5)
- negation_mismatch (lexical): difference in negation words ("not", "never"...) vs reference

When a question has several reference answers, each similarity uses the closest one.
"""

import math
import re
from dataclasses import dataclass

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ml.embeddings import embed

FEATURE_NAMES: tuple[str, ...] = (
    "tfidf_cosine",
    "embed_cosine_ref",
    "embed_cosine_question",
    "ref_token_recall",
    "answer_token_precision",
    "new_info_recall",
    "question_token_share",
    "log_answer_tokens",
    "length_ratio",
    "negation_mismatch",
)
EMBEDDING_FEATURES = {"embed_cosine_ref", "embed_cosine_question"}

_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
NEGATIONS = {
    "no",
    "not",
    "never",
    "none",
    "nothing",
    "nobody",
    "neither",
    "nor",
    "cannot",
    "without",
    "isn't",
    "aren't",
    "doesn't",
    "don't",
    "didn't",
    "won't",
    "can't",
    "wasn't",
    "weren't",
    "shouldn't",
    "wouldn't",
    "couldn't",
    "hasn't",
    "haven't",
}
# A short, fixed list of very common words that carry little meaning on their own.
STOPWORDS = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "but",
    "if",
    "of",
    "to",
    "in",
    "on",
    "at",
    "by",
    "for",
    "with",
    "from",
    "as",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "being",
    "it",
    "its",
    "this",
    "that",
    "these",
    "those",
    "there",
    "their",
    "they",
    "them",
    "he",
    "she",
    "his",
    "her",
    "we",
    "you",
    "your",
    "i",
    "me",
    "my",
    "our",
    "so",
    "than",
    "then",
    "too",
    "very",
    "can",
    "will",
    "would",
    "should",
    "could",
    "do",
    "does",
    "did",
    "has",
    "have",
    "had",
    "which",
    "what",
    "when",
    "where",
    "who",
    "why",
    "how",
    "because",
    "also",
    "into",
    "about",
    "just",
    "some",
    "any",
    "each",
    "other",
    "such",
    "same",
    "both",
}


@dataclass(frozen=True)
class AnswerPair:
    question: str
    references: tuple[str, ...]
    answer: str


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _stem(word: str) -> str:
    """A deliberately tiny stemmer, so word forms match: "connected", "connects" and
    "connecting" all become "connect"; "batteries" becomes "battery"; "wires" becomes "wire".
    (A real stemmer such as Porter's handles far more cases; this keeps the code readable.)"""
    if word.endswith("ing") and len(word) >= 6:
        return word[:-3]
    if word.endswith("ed") and len(word) >= 5:
        return word[:-2]
    if word.endswith("ies") and len(word) >= 5:
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "zes", "ches", "shes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) >= 4:
        return word[:-1]
    return word


def content_words(text: str) -> set[str]:
    return {_stem(t) for t in tokens(text) if t not in STOPWORDS and t not in NEGATIONS}


def _negations(text: str) -> int:
    lowered = text.lower()
    return sum(1 for t in tokens(lowered) if t in NEGATIONS) + lowered.count("n't")


def _share(part: set[str], whole: set[str]) -> float:
    return len(part & whole) / len(whole) if whole else 0.0


class PairFeatureExtractor(BaseEstimator, TransformerMixin):  # type: ignore[misc]
    """A scikit-learn transformer: list[AnswerPair] -> feature matrix.

    `fit` learns the TF-IDF vocabulary and word weights from the training texts only.
    Inside cross-validation it is re-fitted on each training fold, so no information
    from validation or test answers leaks into the features.
    """

    def __init__(self, features: tuple[str, ...] = FEATURE_NAMES) -> None:
        self.features = features

    def fit(self, pairs: list[AnswerPair], y: object = None) -> "PairFeatureExtractor":
        unknown = set(self.features) - set(FEATURE_NAMES)
        if unknown:
            raise ValueError(f"Unknown features: {sorted(unknown)}")
        corpus = [p.answer for p in pairs] + sorted({r for p in pairs for r in p.references})
        self.vectorizer_ = TfidfVectorizer(lowercase=True, sublinear_tf=True, ngram_range=(1, 2))
        self.vectorizer_.fit(corpus)
        self.feature_names_ = tuple(self.features)
        return self

    def get_feature_names_out(self, input_features: object = None) -> np.ndarray:
        return np.array(self.feature_names_, dtype=object)

    def transform(self, pairs: list[AnswerPair]) -> np.ndarray:
        wanted = self.feature_names_
        use_embeddings = bool(EMBEDDING_FEATURES & set(wanted))
        if use_embeddings:
            texts = [t for p in pairs for t in (p.question, p.answer, *p.references)]
            unique = list(dict.fromkeys(texts))
            vectors = dict(zip(unique, embed(unique), strict=True))

        all_refs = list(dict.fromkeys(r for p in pairs for r in p.references))
        ref_tfidf = dict(zip(all_refs, self.vectorizer_.transform(all_refs), strict=True))
        answer_tfidf = self.vectorizer_.transform([p.answer for p in pairs])

        rows = []
        for i, pair in enumerate(pairs):
            refs = pair.references or ("",)
            answer_words = content_words(pair.answer)
            question_words = content_words(pair.question)
            ref_words = [content_words(r) for r in refs]
            answer_vec = answer_tfidf[i]
            values: dict[str, float] = {
                "tfidf_cosine": max(
                    float(answer_vec.multiply(ref_tfidf[r]).sum()) if r in ref_tfidf else 0.0
                    for r in refs
                ),
                "ref_token_recall": max(_share(answer_words, rw) for rw in ref_words),
                "answer_token_precision": max(_share(rw, answer_words) for rw in ref_words),
                "new_info_recall": max(
                    _share(answer_words, rw - question_words) for rw in ref_words
                ),
                "question_token_share": _share(question_words, answer_words),
                "log_answer_tokens": math.log1p(len(tokens(pair.answer))),
            }
            mean_ref_len = sum(len(tokens(r)) for r in refs) / len(refs)
            values["length_ratio"] = min(len(tokens(pair.answer)) / max(mean_ref_len, 1.0), 5.0)

            best_ref = refs[0]
            if use_embeddings:
                a = vectors[pair.answer]
                sims = [float(a @ vectors[r]) for r in refs]
                best_ref = refs[int(np.argmax(sims))]
                values["embed_cosine_ref"] = max(sims)
                values["embed_cosine_question"] = float(a @ vectors[pair.question])
            values["negation_mismatch"] = float(
                min(abs(_negations(pair.answer) - _negations(best_ref)), 3)
            )
            rows.append([values[name] for name in wanted])
        return np.asarray(rows, dtype=np.float64)
