"""Configurable embedding provider abstraction (local vector model + Gemini API)."""

from abc import ABC, abstractmethod
import hashlib
import logging
import math
import re
from typing import List

import httpx

from app.core.config import Settings
from app.core.security import redact_secrets

logger = logging.getLogger(__name__)


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def split_code_tokens(text: str) -> List[str]:
    """Tokenize Python identifiers (snake_case & camelCase) and prose into lowercase terms."""
    # Expand camelCase boundaries first
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text or "")
    expanded = expanded.replace("_", " ").replace(".", " ")
    raw_tokens = re.findall(r"[a-zA-Z]{2,}", expanded.lower())
    stop = {
        "def", "return", "self", "cls", "none", "true", "false", "import", "from",
        "if", "else", "elif", "for", "while", "try", "except", "finally", "with",
        "as", "in", "is", "not", "and", "or", "pass", "the", "this", "that", "str",
        "int", "float", "bool", "dict", "list", "any", "optional",
    }
    return [t for t in raw_tokens if t not in stop]


class EmbeddingProvider(ABC):
    provider_name: str

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the active embedding model."""

    @abstractmethod
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Return normalized float embedding vectors aligned with input texts."""


class LocalHashedEmbeddingProvider(EmbeddingProvider):
    """Deterministic, zero-network local vector embedding using signed feature hashing.

    Produces fixed-dimension L2-normalized vectors that support incremental updates
    (chunk vectors remain comparable across re-indexes without refitting a global vocab).
    """

    provider_name = "local"

    def __init__(self, settings: Settings, dim: int = 128):
        super().__init__(settings)
        self._dim = max(32, min(dim, 512))

    @property
    def model_name(self) -> str:
        return self.settings.embedding_model or f"hashed-local-{self._dim}d"

    def _embed_one(self, text: str) -> List[float]:
        vec = [0.0] * self._dim
        tokens = split_code_tokens(text)
        # Include unigrams and adjacent bigrams for sharper semantic matching
        features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
        if not features:
            return vec

        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            # Light sublinear weight bump for bigrams
            weight = 1.25 if "_" in feat else 1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [round(v / norm, 5) for v in vec]
        return vec

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_one(t) for t in texts]


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Google Gemini text-embedding REST adapter (secret-redacted before sending)."""

    provider_name = "gemini"
    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    @property
    def model_name(self) -> str:
        return self.settings.embedding_model or "text-embedding-004"

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        key = self.settings.gemini_api_key.strip()
        if not key:
            raise ValueError("GEMINI_API_KEY is not configured for Gemini embeddings.")
        url = f"{self._BASE_URL}/{self.model_name}:embedContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": key}
        vectors: List[List[float]] = []
        with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
            for raw in texts:
                clean, _ = redact_secrets(raw)
                body = {"content": {"parts": [{"text": clean[:8000]}]}}
                resp = client.post(url, headers=headers, json=body)
                resp.raise_for_status()
                vals = (resp.json().get("embedding") or {}).get("values") or []
                vectors.append([round(float(v), 6) for v in vals])
        return vectors


def get_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Factory returning the configured embedding provider (local or Gemini) with safe local fallback."""
    name = (settings.embedding_provider or "local").strip().lower()
    if name == "gemini" and settings.gemini_api_key.strip():
        return GeminiEmbeddingProvider(settings)
    if name != "local":
        logger.warning(
            "Embedding provider '%s' unavailable; falling back to local vector embeddings.", name
        )
    return LocalHashedEmbeddingProvider(settings, dim=settings.embedding_dimensions)
