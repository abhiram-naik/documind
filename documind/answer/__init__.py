"""Answer writers: an extractive one (demo mode, no API key) and Claude (live mode)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

NOT_FOUND = "I could not find an answer to that in the selected documents."

_CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass
class Answer:
    text: str
    cited: list[int] = field(default_factory=list)  # 1-based source numbers, in order of first use
    model: str = "extractive"
    input_tokens: int = 0
    output_tokens: int = 0
    found: bool = True


def normalise_citations(text: str, n_sources: int) -> tuple[str, list[int]]:
    """Rewrite "[1, 3]" as "[1][3]", drop markers that point at no source, list cited numbers."""
    cited: list[int] = []

    def repl(m: re.Match) -> str:
        nums = [int(x) for x in re.split(r"\s*,\s*", m.group(1))]
        good = [n for n in nums if 1 <= n <= n_sources]
        for n in good:
            if n not in cited:
                cited.append(n)
        return "".join(f"[{n}]" for n in good)

    return _CITE.sub(repl, text), cited
