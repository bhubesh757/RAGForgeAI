"""Deterministic feature-hashing embeddings (local demo provider, no network, no model).

Each text is tokenized into lowercase word tokens plus character n-grams of every word.
Every feature is hashed (BLAKE2b, stable across processes) to a bucket and a sign, the
weighted counts are accumulated and the vector is L2-normalized. Texts sharing words or
word fragments therefore get a positive cosine similarity, which makes retrieval behave
sensibly for demos and tests. This is *lexical* similarity only; it is not semantic.
"""

import hashlib
import math
import re

from app.providers.embeddings.base import EmbeddingProvider

LOCAL_HASH_PROVIDER_ID = "local-hash"
LOCAL_HASH_MODEL = "feature-hash-v1"
_DISPLAY_NAME = "Local hashing embeddings (local demo)"

_WORD_PATTERN = re.compile(r"\w+", re.UNICODE)
_NON_SPACE_PATTERN = re.compile(r"\S")
_CHAR_NGRAM_SIZE = 3
_WORD_BOUNDARY_MARKER = "#"
_WORD_FEATURE_WEIGHT = 1.0
_NGRAM_FEATURE_WEIGHT = 0.5
_HASH_DIGEST_BYTES = 8
_SIGN_BIT_MASK = 1 << 63
_WORD_FEATURE_PREFIX = "w:"
_NGRAM_FEATURE_PREFIX = "g:"


def _features(text: str) -> list[tuple[str, float]]:
    """Return weighted features for ``text`` (words and character n-grams)."""
    words = [word.lower() for word in _WORD_PATTERN.findall(text)]
    if not words:
        # Text without word characters (e.g. only punctuation): use its symbols.
        words = _NON_SPACE_PATTERN.findall(text)
    features: list[tuple[str, float]] = []
    for word in words:
        features.append((_WORD_FEATURE_PREFIX + word, _WORD_FEATURE_WEIGHT))
        padded = f"{_WORD_BOUNDARY_MARKER}{word}{_WORD_BOUNDARY_MARKER}"
        for start in range(max(len(padded) - _CHAR_NGRAM_SIZE + 1, 1)):
            ngram = padded[start : start + _CHAR_NGRAM_SIZE]
            features.append((_NGRAM_FEATURE_PREFIX + ngram, _NGRAM_FEATURE_WEIGHT))
    return features


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """Feature-hashing embedding provider labeled as local demo."""

    provider_id = LOCAL_HASH_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = True

    def __init__(self, dimension: int) -> None:
        """Create a provider producing vectors of ``dimension`` components."""
        self._dimension = dimension

    @property
    def model(self) -> str:
        """Feature hashing scheme version."""
        return LOCAL_HASH_MODEL

    @property
    def dimension(self) -> int:
        """Configured vector length."""
        return self._dimension

    @property
    def configured(self) -> bool:
        """Always available (no credentials needed)."""
        return True

    def _embed_one(self, text: str) -> list[float]:
        """Embed a single text deterministically.

        Raises:
            ValueError: if ``text`` contains no non-whitespace characters (a zero vector
                has no defined cosine similarity).
        """
        features = _features(text)
        if not features:
            raise ValueError("Cannot embed text without any non-whitespace characters")
        vector = [0.0] * self._dimension
        for feature, weight in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=_HASH_DIGEST_BYTES)
            value = int.from_bytes(digest.digest(), "big")
            sign = -1.0 if value & _SIGN_BIT_MASK else 1.0
            vector[value % self._dimension] += sign * weight
        norm = math.sqrt(sum(component * component for component in vector))
        if norm == 0.0:
            # Every feature cancelled out; fall back to the strongest single feature.
            feature, weight = features[0]
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=_HASH_DIGEST_BYTES)
            vector[int.from_bytes(digest.digest(), "big") % self._dimension] = weight
            norm = weight
        return [component / norm for component in vector]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed every text (CPU-only, deterministic)."""
        return [self._embed_one(text) for text in texts]
