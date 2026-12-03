"""Live-mode answers written by Claude, grounded in the retrieved chunks.

A single Messages API call: the numbered sources go in the user turn, and the system prompt asks
for inline [n] citations. Citations that point at no source are removed before they reach the UI.
"""

from __future__ import annotations

from typing import Any

import anthropic

from ..engine import Hit
from . import NOT_FOUND, Answer, normalise_citations

SYSTEM = f"""You answer questions about the user's documents using only the numbered sources provided.

Rules:
- Use only facts stated in the sources. Do not use outside knowledge.
- After every sentence that states a fact, cite its source number in square brackets, like [2] or [1][3].
- Be concise: usually two to four sentences. Quote exact numbers, dates and names from the sources.
- If the sources do not contain the answer, reply exactly: "{NOT_FOUND}"
- Write plain prose with no headings and no lists unless the question asks for a list."""


class ClaudeAnswerError(Exception):
    pass


def format_sources(hits: list[Hit], doc_names: dict[str, str]) -> str:
    parts = []
    for i, h in enumerate(hits, start=1):
        name = doc_names.get(h.chunk.doc_id, h.chunk.doc_id)
        parts.append(f"[{i}] {name}, page {h.chunk.page}\n{h.chunk.text}")
    return "\n\n".join(parts)


class ClaudeAnswerer:
    def __init__(self, model: str, effort: str = "low", client: Any | None = None):
        self.model, self.effort = model, effort
        # The zero-argument client reads ANTHROPIC_API_KEY from the environment.
        self.client = client or anthropic.Anthropic(max_retries=2, timeout=120.0)

    def answer(self, question: str, hits: list[Hit], doc_names: dict[str, str]) -> Answer:
        if not hits:
            return Answer(NOT_FOUND, model=self.model, found=False)
        prompt = f"<sources>\n{format_sources(hits, doc_names)}\n</sources>\n\nQuestion: {question}"
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort},
                # If the model declines a request, the API retries it on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            raise ClaudeAnswerError("Anthropic API key is missing or invalid") from exc
        except anthropic.RateLimitError as exc:
            raise ClaudeAnswerError("Anthropic API rate limit reached; try again in a minute") from exc
        except anthropic.APIStatusError as exc:
            raise ClaudeAnswerError(f"Anthropic API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise ClaudeAnswerError("could not reach the Anthropic API") from exc

        if response.stop_reason == "refusal":
            raise ClaudeAnswerError("the model declined to answer this question")
        raw = "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
        text, cited = normalise_citations(raw, len(hits))
        usage = getattr(response, "usage", None)
        return Answer(
            text=text or NOT_FOUND,
            cited=cited,
            model=getattr(response, "model", self.model) or self.model,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            found=NOT_FOUND not in text and bool(text),
        )
