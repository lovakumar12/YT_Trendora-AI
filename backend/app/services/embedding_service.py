"""Local multilingual embeddings (ONNX / FastEmbed + 512MB-safe fallback) and script-aware language detection."""

from __future__ import annotations

import hashlib
import logging
import math
import os
from pathlib import Path
import re
import threading
from typing import Iterable

from langdetect import DetectorFactory, LangDetectException, detect

from app.core.config import get_settings

DetectorFactory.seed = 42
logger = logging.getLogger(__name__)

TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
LATIN_RE = re.compile(r"[A-Za-z]")


def detect_container_memory_mb() -> int | None:
    """Detect Linux container cgroup RAM limit in MB (returns None if unlimited/unknown)."""
    for path_str in (
        "/sys/fs/cgroup/memory.max",
        "/sys/fs/cgroup/memory/memory.limit_in_bytes",
    ):
        p = Path(path_str)
        if not p.exists():
            continue
        try:
            raw = p.read_text(encoding="utf-8").strip()
            if raw.isdigit():
                val = int(raw)
                # Ignore kernel sentinel "unlimited" (~2^63)
                if 0 < val < 1 << 50:
                    return max(1, val // (1024 * 1024))
        except OSError:
            continue
    return None


def detect_language_code(text: str) -> str:
    """
    Detect Telugu, Hindi, English, mixed-script, or other languages reliably.
    Checks Unicode script blocks first (short comments break pure statistical n-gram detectors),
    then falls back to langdetect.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return "unknown"

    has_telugu = bool(TELUGU_RE.search(cleaned))
    has_hindi = bool(DEVANAGARI_RE.search(cleaned))
    has_latin = bool(LATIN_RE.search(cleaned))

    if has_telugu and has_latin:
        return "te-en"
    if has_hindi and has_latin:
        return "hi-en"
    if has_telugu:
        return "te"
    if has_hindi:
        return "hi"

    if len(cleaned) < 4:
        return "en" if has_latin else "unknown"

    try:
        lang = detect(cleaned)
        return lang[:16]
    except LangDetectException:
        return "en" if has_latin else "unknown"


class EmbeddingService:
    """
    Local multilingual embedding generator.
    Uses FastEmbed ONNX Runtime (paraphrase-multilingual-MiniLM-L12-v2, 384 dims) when container RAM > 900 MB,
    and automatically switches to a zero-OOM 384-d multilingual character n-gram + token projection
    on memory-constrained 512 MB containers (e.g., Render Free tier). Never calls a second hosted LLM provider.
    """

    _lock = threading.Lock()
    _model = None
    _fastembed_failed = False

    def __init__(self):
        self.settings = get_settings()

    def should_use_lightweight(self) -> bool:
        if os.getenv("USE_DETERMINISTIC_TEST_EMBEDDINGS") == "1":
            return True
        mode = self.settings.embedding_backend.lower().strip()
        if mode == "lightweight":
            return True
        if mode == "fastembed":
            return self._fastembed_failed
        if self._fastembed_failed:
            return True
        mem_mb = detect_container_memory_mb()
        if mem_mb is not None and mem_mb <= 900:
            return True
        return False

    def active_backend_name(self) -> str:
        return "lightweight-multilingual-384" if self.should_use_lightweight() else "fastembed-onnx"

    def _get_model(self):
        if self.should_use_lightweight():
            return None
        with self._lock:
            if self._model is None and not self._fastembed_failed:
                try:
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(
                        model_name=self.settings.embedding_model_name,
                        threads=1,
                    )
                except Exception as exc:
                    logger.warning(
                        "FastEmbed unavailable or exceeded memory (%s); falling back to lightweight local multilingual 384-d embeddings.",
                        exc,
                    )
                    self._fastembed_failed = True
                    return None
            return self._model

    def validate_dimension(self, vector: list[float]) -> list[float]:
        expected = self.settings.embedding_dimension
        if len(vector) != expected:
            raise ValueError(
                f"Embedding dimension mismatch: expected {expected}, got {len(vector)}."
            )
        return vector

    def embed_texts(self, texts: Iterable[str]) -> list[list[float]]:
        items = [t if t and t.strip() else " " for t in texts]
        if not items:
            return []

        model = self._get_model()
        if model is None:
            return [
                self.validate_dimension(self._lightweight_multilingual_vector(t))
                for t in items
            ]

        try:
            vectors = [
                self.validate_dimension([float(x) for x in vec])
                for vec in model.embed(items, batch_size=8)
            ]
            return vectors
        except Exception as exc:
            logger.warning(
                "FastEmbed inference failed (%s); switching to lightweight local multilingual 384-d embeddings.",
                exc,
            )
            self._fastembed_failed = True
            return [
                self.validate_dimension(self._lightweight_multilingual_vector(t))
                for t in items
            ]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]

    def _lightweight_multilingual_vector(self, text: str) -> list[float]:
        """
        Subword character n-gram + word token feature-hashed 384-d L2-normalized vector.
        Works across Telugu, Hindi, English, and mixed-script text with < 1 MB RAM.
        """
        dim = self.settings.embedding_dimension
        vec = [0.0] * dim
        lowered = re.sub(r"\s+", " ", text.lower().strip()) or " "
        tokens = re.findall(r"\w+", lowered, flags=re.UNICODE) or [lowered]

        features: list[tuple[str, float]] = [(f"w:{tok}", 2.0) for tok in tokens]
        padded = f"^{lowered[:400]}$"
        for n in (3, 4):
            for i in range(max(0, len(padded) - n + 1)):
                features.append((f"c{n}:{padded[i : i + n]}", 1.0))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "big") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 6) for v in vec]
