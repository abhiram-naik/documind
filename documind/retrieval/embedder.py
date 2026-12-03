"""A dependency-free text embedder: signed feature hashing of words, bigrams and character n-grams.

Why not a neural model? The free hosting tier has 512 MB of RAM and no GPU, and a transformer
plus PyTorch would not fit. Character n-grams still give the dense side something BM25 lacks:
it matches word variants and typos ("replicaton" ~ "replication", "reimburse" ~ "reimbursed").
Anything with an ``embed(texts) -> np.ndarray`` method can replace it (see ``Embedder``).
"""

from __future__ import annotations

import hashlib
from typing import Protocol

import numpy as np

from .. import text as T


class Embedder(Protocol):
    dim: int
    name: str

    def embed(self, texts: list[str]) -> np.ndarray: ...


def _h(feature: str) -> int:
    # blake2b is stable across processes (Python's hash() is salted per run).
    return int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "little")


class HashingEmbedder:
    name = "hashed-ngrams"

    def __init__(self, dim: int = 1024, char_ngrams: tuple[int, ...] = (3, 4, 5)):
        self.dim = dim
        self.char_ngrams = char_ngrams
        self._cache: dict[str, tuple[int, float]] = {}

    def _slot(self, feature: str) -> tuple[int, float]:
        hit = self._cache.get(feature)
        if hit is None:
            h = _h(feature)
            hit = (h % self.dim, 1.0 if (h >> 63) & 1 else -1.0)
            if len(self._cache) < 200_000:
                self._cache[feature] = hit
        return hit

    def _features(self, text: str) -> dict[str, float]:
        feats: dict[str, float] = {}
        toks = [w for w in T.words(text) if w not in T.STOP_WORDS]
        for w in toks:
            stemmed = T.stem(w)
            feats["w:" + stemmed] = feats.get("w:" + stemmed, 0.0) + 1.0
            padded = f"<{w}>"
            for n in self.char_ngrams:
                for i in range(max(1, len(padded) - n + 1)):
                    key = "c:" + padded[i : i + n]
                    feats[key] = feats.get(key, 0.0) + 0.25
        for a, b in zip(toks, toks[1:], strict=False):
            key = f"b:{T.stem(a)}_{T.stem(b)}"
            feats[key] = feats.get(key, 0.0) + 0.75
        return feats

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, t in enumerate(texts):
            for feat, weight in self._features(t).items():
                slot, sign = self._slot(feat)
                out[row, slot] += sign * np.sqrt(weight)  # sublinear term frequency
            norm = np.linalg.norm(out[row])
            if norm > 0:
                out[row] /= norm
        return out
