"""Reciprocal Rank Fusion: merge ranked lists without having to calibrate their score scales.

score(d) = sum over lists of  weight / (k + rank_in_list(d))   (rank starts at 1)

BM25 scores are unbounded and cosine scores live in [-1, 1], so adding raw scores would let one
side dominate; RRF only looks at ranks. k = 60 is the constant from the original paper.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Fused:
    chunk_id: str
    score: float
    bm25_rank: int | None = None
    bm25_score: float | None = None
    vector_rank: int | None = None
    vector_score: float | None = None


def rrf(
    bm25: list[tuple[str, float]],
    vector: list[tuple[str, float]],
    k: int = 60,
    w_bm25: float = 1.0,
    w_vector: float = 1.0,
) -> list[Fused]:
    fused: dict[str, Fused] = {}
    for rank, (cid, s) in enumerate(bm25, start=1):
        f = fused.setdefault(cid, Fused(cid, 0.0))
        f.score += w_bm25 / (k + rank)
        f.bm25_rank, f.bm25_score = rank, s
    for rank, (cid, s) in enumerate(vector, start=1):
        f = fused.setdefault(cid, Fused(cid, 0.0))
        f.score += w_vector / (k + rank)
        f.vector_rank, f.vector_score = rank, s
    return sorted(fused.values(), key=lambda f: (-f.score, f.chunk_id))
