"""Tokenisation shared by BM25, the embedder and the extractive answerer.

Deliberately small and dependency-free: lowercase, split on non-alphanumerics, drop stop words,
then a light suffix-stripping stemmer so "replicas"/"replica" and "elected"/"election" can match.
"""

from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_ZERO_DECIMALS = re.compile(r"\.0+$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")

STOP_WORDS = frozenset(
    """a about above after again against all am an and any are as at be because been before being below
    between both but by can could did do does doing down during each few for from further had has have
    having he her here hers herself him himself his how i if in into is it its itself just me more most my
    myself no nor not now of off on once only or other our ours ourselves out over own same she should so
    some such than that the their theirs them themselves then there these they this those through to too
    under until up very was we were what when where which while who whom why will with would you your
    yours yourself yourselves also may must per get gets got does""".split()
)

# Order matters: longest suffixes first.
_SUFFIXES = ("ational", "ization", "fulness", "iveness", "ations", "ation", "ions", "ion", "ness",
             "ings", "ing", "ies", "ied", "edly", "ed", "ers", "er", "es", "ly", "al", "s")
_KEEP_DOUBLE = set("lsz")


def stem(word: str) -> str:
    """A light stemmer: strips common English suffixes so that word variants share one index term.

    vote/votes/voted -> vot, split/splitting -> split, approve/approval -> approv.
    """
    if len(word) <= 3 or not word.isalpha():
        return word
    base = word
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            base = word[: -len(suf)]
            if suf in ("ies", "ied"):
                base += "y"
            elif suf == "es" and not re.search(r"(s|x|z|ch|sh)$", base):
                base = word[:-1]  # "votes" -> "vote", but "boxes" -> "box"
            elif suf == "al" and len(base) < 4:
                base = word
            break
    if base != word and len(base) >= 4 and base[-1] == base[-2] and base[-1] not in _KEEP_DOUBLE \
            and base[-1] not in "aeiou":
        base = base[:-1]  # "splitt" -> "split"
    if base.endswith("e") and len(base) >= 4:
        base = base[:-1]  # "vote" -> "vot", matching "voted" -> "vot"
    return base


def words(text: str) -> list[str]:
    """Lower-cased raw tokens. Numbers such as 99.95 stay whole, and "95.0" is written as "95"."""
    return [_ZERO_DECIMALS.sub("", t) if t[0].isdigit() else t for t in _TOKEN.findall(text.lower())]


def tokenize(text: str) -> list[str]:
    """Index terms: stop words removed, stemmed."""
    return [stem(w) for w in words(text) if w not in STOP_WORDS]


def split_sentences(text: str) -> list[str]:
    """Split into sentences; a line break also ends a sentence (headings sit on their own line)."""
    out: list[str] = []
    for line in text.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out.extend(s.strip() for s in _SENTENCE.split(line) if s.strip())
    return out
