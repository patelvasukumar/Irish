"""
Text -> embedding (a list of numbers that captures meaning) and the maths
used to compare them.

Uses fastembed (free, runs offline on the laptop, ONNX - no GPU needed).
The model is downloaded once on first use and cached.
"""
from __future__ import annotations

import math
import threading
import time
from pathlib import Path
from typing import Sequence

Vector = list[float]

# Calibrated on the sample resume vs. postings with BAAI/bge-small-en-v1.5:
# a matching junior-dev posting scores ~0.76, a nurse or truck driver ~0.55.
FIT_LOW = 0.55   # at or below -> 0 % fit
FIT_HIGH = 0.80  # at or above -> 100 % fit
DUPLICATE_SIMILARITY = 0.97  # same posting, even if reworded or from another site

CHUNK_CHARS = 1500  # long texts are split, embedded, then averaged


class EmbeddingUnavailable(RuntimeError):
    """fastembed is not installed or the model could not be loaded."""


def chunks(text: str, size: int = CHUNK_CHARS) -> list[str]:
    text = " ".join((text or "").split())
    return [text[i:i + size] for i in range(0, len(text), size)] or [""]


def normalize(v: Sequence[float]) -> Vector:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [float(x) / n for x in v]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Similarity of two vectors, -1..1 (1 = same meaning)."""
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def fit_score(similarity: float) -> int:
    """Map raw similarity to a 0-100 'overall fit' a person can read."""
    pct = (similarity - FIT_LOW) / (FIT_HIGH - FIT_LOW) * 100
    return int(round(max(0.0, min(100.0, pct))))


class Embedder:
    """Lazy wrapper around a fastembed model (loaded on first call).

    If the model cannot be loaded (no internet for the first download, a blocked
    network, fastembed missing), the error is remembered for `retry_after_seconds`.
    Without this, every upload, posting and match waited ~40 seconds while
    fastembed retried the download.
    """

    def __init__(self, model_name: str, cache_dir: Path | None = None, retry_after_seconds: float = 600) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.retry_after_seconds = retry_after_seconds
        self._model = None
        self._error: str | None = None
        self._failed_at: float | None = None
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        """'ready', 'not loaded' or 'unavailable: <reason>' - never loads the model."""
        if self._model is not None:
            return "ready"
        if self._error:
            return f"unavailable: {self._error}"
        return "loading" if self._lock.locked() else "not loaded"

    def _load(self):
        model = self._model
        if model is not None:
            return model
        # Never make a request wait while another thread loads (or downloads) the model:
        # the caller gets "still loading" and the app carries on without semantic match.
        if not self._lock.acquire(blocking=False):
            raise EmbeddingUnavailable(
                f"The embedding model {self.model_name} is still loading (the first start downloads it)."
            )
        try:
            if self._model is None:
                if self._failed_at is not None and time.monotonic() - self._failed_at < self.retry_after_seconds:
                    raise EmbeddingUnavailable(self._error or "embedding model unavailable")
                try:
                    from fastembed import TextEmbedding
                except ImportError as exc:
                    self._remember_failure("fastembed is not installed (pip install fastembed)")
                    raise EmbeddingUnavailable(self._error) from exc
                try:
                    self._model = TextEmbedding(
                        self.model_name, cache_dir=str(self.cache_dir) if self.cache_dir else None
                    )
                except Exception as exc:  # noqa: BLE001 - download / ONNX errors
                    first_line = (str(exc).strip().splitlines() or [exc.__class__.__name__])[0][:200]
                    self._remember_failure(f"Could not load embedding model {self.model_name}: {first_line}")
                    raise EmbeddingUnavailable(self._error) from exc
                self._error, self._failed_at = None, None
            return self._model
        finally:
            self._lock.release()

    def _remember_failure(self, message: str) -> None:
        self._error, self._failed_at = message, time.monotonic()

    def warm_up(self) -> str:
        """Load the model now (called once in the background when the backend starts)."""
        try:
            self._load()
        except EmbeddingUnavailable:
            pass
        return self.state

    def embed(self, text: str) -> Vector:
        """One normalized vector for a whole document (chunks averaged)."""
        model = self._load()
        vectors = [list(v) for v in model.embed(chunks(text))]
        mean = [sum(col) / len(vectors) for col in zip(*vectors)]
        return normalize(mean)
