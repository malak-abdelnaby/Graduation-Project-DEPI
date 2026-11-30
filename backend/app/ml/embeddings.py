"""Sentence embeddings with all-MiniLM-L6-v2 (docs/decisions/0005-local-embeddings.md).

An *embedding* turns a sentence into a list of 384 numbers, such that sentences with
similar meaning get similar lists, even when they use different words. Comparing two
embeddings with cosine similarity gives a "semantic similarity" between -1 and 1.

The model is loaded once per process (it takes a second or two) and runs on the CPU.
Embeddings are cached by text, because training computes features for the same reference
answers many times.
"""

import logging
import os
import threading
from functools import lru_cache
from typing import TYPE_CHECKING

import numpy as np

from app.core.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)
EMBEDDING_DIM = 384

_cache: dict[str, np.ndarray] = {}
_lock = threading.Lock()


@lru_cache
def get_encoder() -> "SentenceTransformer":
    from sentence_transformers import SentenceTransformer  # heavy import, done lazily

    settings = get_settings()
    cache_dir = settings.embedding_cache_dir or os.environ.get("EMBEDDING_CACHE_DIR")
    model = SentenceTransformer(
        settings.embedding_model,
        revision=settings.embedding_revision,
        cache_folder=cache_dir,
        device="cpu",
        local_files_only=os.environ.get("HF_HUB_OFFLINE") == "1",
    )
    logger.info("embedding model loaded", extra={"fields": {"model": settings.embedding_model}})
    return model


def embedding_model_id() -> str:
    settings = get_settings()
    return f"{settings.embedding_model}@{settings.embedding_revision}"


def embed(texts: list[str]) -> np.ndarray:
    """Return unit-length embeddings, one row per text (cosine similarity = dot product)."""
    missing = sorted({t for t in texts if t not in _cache})
    if missing:
        vectors = get_encoder().encode(
            missing, batch_size=64, normalize_embeddings=True, show_progress_bar=False
        )
        with _lock:
            for text, vector in zip(missing, vectors, strict=True):
                _cache[text] = np.asarray(vector, dtype=np.float32)
    if not texts:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
    return np.vstack([_cache[t] for t in texts])


# ---------- multilingual model (ADR-0011) ----------
# Used where text may not be English: relevance of non-English answers and job matching.
# The English model above stays unchanged for the trained ML model (its features).

_ml_cache: dict[str, np.ndarray] = {}


@lru_cache
def get_multilingual_encoder() -> "SentenceTransformer":
    from sentence_transformers import SentenceTransformer

    settings = get_settings()
    cache_dir = settings.embedding_cache_dir or os.environ.get("EMBEDDING_CACHE_DIR")
    model = SentenceTransformer(
        settings.multilingual_embedding_model,
        revision=settings.multilingual_embedding_revision,
        cache_folder=cache_dir,
        device="cpu",
        local_files_only=os.environ.get("HF_HUB_OFFLINE") == "1",
    )
    logger.info(
        "multilingual embedding model loaded",
        extra={"fields": {"model": settings.multilingual_embedding_model}},
    )
    return model


def multilingual_model_id() -> str:
    settings = get_settings()
    return f"{settings.multilingual_embedding_model}@{settings.multilingual_embedding_revision}"


def embed_multilingual(texts: list[str], cache: bool = True) -> np.ndarray:
    """Unit-length multilingual embeddings (384 dims), one row per text."""
    if not texts:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
    missing = (
        sorted({t for t in texts if t not in _ml_cache}) if cache else list(dict.fromkeys(texts))
    )
    if missing:
        vectors = get_multilingual_encoder().encode(
            missing, batch_size=32, normalize_embeddings=True, show_progress_bar=False
        )
        local = {t: np.asarray(v, dtype=np.float32) for t, v in zip(missing, vectors, strict=True)}
        if cache:
            with _lock:
                if len(_ml_cache) > 20000:
                    _ml_cache.clear()
                _ml_cache.update(local)
        else:
            return np.vstack([local[t] for t in texts])
    return np.vstack([_ml_cache[t] for t in texts])
