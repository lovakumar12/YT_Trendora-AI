"""Local multilingual embeddings (ONNX / FastEmbed) and script-aware language detection."""

from __future__ import annotations

import hashlib
import math
import os
import re
import threading
from typing import Iterable

from langdetect import DetectorFactory, LangDetectException, detect

from app.core.config import get_settings

DetectorFactory.seed = 42

TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
LATIN_RE = re.compile(r"[A-Za-z]")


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
    Local multilingual embedding generator using FastEmbed ONNX Runtime
    (paraphrase-multilingual-MiniLM-L12-v2, 384 dims). Never calls a second hosted LLM provider.
    """

    _lock = threading.Lock()
    _model = None

    def __init__(self):
        self.settings = get_settings()

    def _get_model(self):
        if os.getenv("USE_DETERMINISTIC_TEST_EMBEDDINGS") == "1":
            return None
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.settings.embedding_model_name)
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
            # Deterministic local hash projection ONLY when explicitly enabled in unit tests.
            return [self.validate_dimension(self._deterministic_test_vector(t)) for t in items]

        vectors = [self.validate_dimension([float(x) for x in vec]) for vec in model.embed(items)]
        return vectors

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]

    def _deterministic_test_vector(self, text: str) -> list[float]:
        dim = self.settings.embedding_dimension
        vec = [0.0] * dim
        tokens = re.findall(r"\w+", text.lower()) or [text.lower()]
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 6) for v in vec]
