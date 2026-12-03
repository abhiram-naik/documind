"""Exact cosine-similarity search over a growable, contiguous numpy matrix."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np


class VectorIndex:
    def __init__(self, dim: int):
        self.dim = dim
        self._matrix = np.zeros((0, dim), dtype=np.float32)
        self._ids: list[str] = []
        self._row: dict[str, int] = {}

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, ids: list[str], vectors: np.ndarray) -> None:
        if vectors.shape != (len(ids), self.dim):
            raise ValueError("vector shape does not match ids/dim")
        for cid in ids:
            if cid in self._row:
                self.remove([cid])
        start = len(self._ids)
        self._matrix = np.vstack([self._matrix, vectors.astype(np.float32)])
        self._ids.extend(ids)
        for i, cid in enumerate(ids):
            self._row[cid] = start + i

    def remove(self, ids: Iterable[str]) -> None:
        drop = {self._row[c] for c in ids if c in self._row}
        if not drop:
            return
        keep = [i for i in range(len(self._ids)) if i not in drop]
        self._matrix = self._matrix[keep]
        self._ids = [self._ids[i] for i in keep]
        self._row = {cid: i for i, cid in enumerate(self._ids)}

    def search(self, query: np.ndarray, k: int = 10, allowed: Iterable[str] | None = None) -> list[tuple[str, float]]:
        if not self._ids:
            return []
        scores = self._matrix @ query.astype(np.float32)  # rows are unit vectors -> cosine
        if allowed is not None:
            mask = np.full(len(self._ids), -np.inf, dtype=np.float32)
            rows = [self._row[c] for c in allowed if c in self._row]
            mask[rows] = 0.0
            scores = scores + mask
        k = min(k, len(self._ids))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top], kind="stable")]
        return [(self._ids[i], float(scores[i])) for i in top if np.isfinite(scores[i]) and scores[i] > 0]
