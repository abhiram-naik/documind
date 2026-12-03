"""Okapi BM25 over an incremental inverted index (add and remove documents without a rebuild)."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable


class BM25Index:
    def __init__(self, k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.postings: dict[str, dict[str, int]] = defaultdict(dict)  # term -> {chunk_id: tf}
        self.lengths: dict[str, int] = {}
        self.total_len = 0

    def __len__(self) -> int:
        return len(self.lengths)

    @property
    def avg_len(self) -> float:
        return self.total_len / len(self.lengths) if self.lengths else 0.0

    def add(self, chunk_id: str, terms: list[str]) -> None:
        if chunk_id in self.lengths:
            self.remove(chunk_id)
        for term, tf in Counter(terms).items():
            self.postings[term][chunk_id] = tf
        self.lengths[chunk_id] = len(terms)
        self.total_len += len(terms)

    def remove(self, chunk_id: str) -> None:
        n = self.lengths.pop(chunk_id, None)
        if n is None:
            return
        self.total_len -= n
        for term in [t for t, docs in self.postings.items() if chunk_id in docs]:
            del self.postings[term][chunk_id]
            if not self.postings[term]:
                del self.postings[term]

    def idf(self, term: str) -> float:
        df = len(self.postings.get(term, ()))
        n = len(self.lengths)
        # The "+1" form is always positive, so very common terms never subtract score.
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, terms: list[str], k: int = 10, allowed: Iterable[str] | None = None) -> list[tuple[str, float]]:
        allowed_set = set(allowed) if allowed is not None else None
        scores: dict[str, float] = defaultdict(float)
        avg = self.avg_len or 1.0
        for term in set(terms):
            docs = self.postings.get(term)
            if not docs:
                continue
            idf = self.idf(term)
            for cid, tf in docs.items():
                if allowed_set is not None and cid not in allowed_set:
                    continue
                norm = tf + self.k1 * (1 - self.b + self.b * self.lengths[cid] / avg)
                scores[cid] += idf * tf * (self.k1 + 1) / norm
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return ranked[:k]
