"""Demo-mode answers: pick the sentences from the retrieved chunks that best match the question.

Deterministic and free. It never writes new words, it only quotes, so every sentence carries the
citation of the chunk it came from. Sentences are scored by the IDF of the question terms they
contain (so rare, specific words count most), with a small penalty for lower-ranked chunks.
"""

from __future__ import annotations

from collections.abc import Callable

from ..engine import Hit
from ..text import split_sentences, tokenize
from . import NOT_FOUND, Answer

MIN_SCORE = 2.0  # below this the best sentence shares too little with the question


def answer_extractive(question: str, hits: list[Hit], idf: Callable[[str], float],
                      max_sentences: int = 2) -> Answer:
    q_terms = set(tokenize(question))
    q_bigrams = set(zip(tokenize(question), tokenize(question)[1:], strict=False))
    candidates: list[tuple[float, int, int, str]] = []
    seen: set[str] = set()
    for src, hit in enumerate(hits, start=1):
        for pos, sent in enumerate(split_sentences(hit.chunk.text)):
            if len(sent.split()) < 5 or sent[-1] not in ".!?:;)" or sent in seen:
                continue  # headings and repeats (chunks overlap by a sentence)
            seen.add(sent)
            terms = tokenize(sent)
            overlap = q_terms.intersection(terms)
            if not overlap:
                continue
            score = sum(idf(t) for t in overlap)
            score += 0.5 * len(q_bigrams.intersection(zip(terms, terms[1:], strict=False)))
            score -= 0.15 * (src - 1)
            candidates.append((score, src, pos, sent))
    if not candidates:
        return Answer(NOT_FOUND, found=False)
    candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
    best = candidates[0][0]
    if best < MIN_SCORE:
        return Answer(NOT_FOUND, found=False)
    chosen = [candidates[0]] + [c for c in candidates[1:] if c[0] >= 0.6 * best][: max_sentences - 1]
    parts, cited = [], []
    for _, src, _, sent in chosen:
        parts.append(f"{sent} [{src}]")
        if src not in cited:
            cited.append(src)
    return Answer(" ".join(parts), cited)
