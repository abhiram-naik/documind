"""Live mode with a fake Anthropic client: no network, no API key."""

import dataclasses
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from documind.answer.claude import ClaudeAnswerer, ClaudeAnswerError
from documind.main import create_app
from documind.service import DocuMind


class FakeMessages:
    def __init__(self, text="The commitment is 99.95% [1]. See also [7].", stop_reason="end_turn", exc=None):
        self.text, self.stop_reason, self.exc = text, stop_reason, exc
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=self.text)],
            stop_reason=self.stop_reason,
            model="claude-opus-5-5",
            usage=SimpleNamespace(input_tokens=1200, output_tokens=40),
        )


def fake_client(**kw):
    messages = FakeMessages(**kw)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def test_claude_answer_keeps_valid_citations_only(dm):
    client, messages = fake_client()
    hits = dm.engine.search("uptime commitment for Compute", k=3)
    ans = ClaudeAnswerer("claude-opus-5-5", client=client).answer("uptime?", hits, dm.doc_names())
    assert ans.text == "The commitment is 99.95% [1]. See also ."
    assert ans.cited == [1] and ans.input_tokens == 1200
    call = messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert "[1] Helios Cloud SLA.pdf, page" in call["messages"][0]["content"]


def test_refusal_and_api_errors_become_answer_errors(dm):
    hits = dm.engine.search("uptime", k=2)
    client, _ = fake_client(stop_reason="refusal")
    with pytest.raises(ClaudeAnswerError):
        ClaudeAnswerer("m", client=client).answer("q", hits, {})
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.RateLimitError("slow down", response=httpx.Response(429, request=req), body=None)
    client, _ = fake_client(exc=err)
    with pytest.raises(ClaudeAnswerError, match="rate limit"):
        ClaudeAnswerer("m", client=client).answer("q", hits, {})


def test_live_mode_through_api_with_access_code(settings):
    s = dataclasses.replace(settings, live_enabled=True, live_access_code="open-sesame")
    client, _ = fake_client(text="Compute is covered at 99.95% [1].")
    service = DocuMind(s, answerer=ClaudeAnswerer("claude-opus-5-5", client=client))
    with TestClient(create_app(s, service)) as c:
        body = {"question": "What uptime is promised for Compute?", "mode": "live"}
        assert c.post("/api/ask", json=body).status_code == 403
        res = c.post("/api/ask", json=body | {"access_code": "open-sesame"}).json()
    assert res["mode"] == "live" and res["citations"][0]["n"] == 1
    assert res["usage"]["output_tokens"] == 40
