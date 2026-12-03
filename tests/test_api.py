import dataclasses
import time

import pytest
from fastapi.testclient import TestClient

from documind.main import create_app


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:  # "with" runs startup: samples get ingested
        yield c


def wait_job(client, job_id, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_health_config_and_documents(client):
    assert client.get("/api/health").json()["status"] == "ok"
    cfg = client.get("/api/config").json()
    assert cfg["live_enabled"] is False and cfg["uploads_enabled"] is True
    docs = client.get("/api/documents").json()
    assert {d["id"] for d in docs} == {"sample-helios-sla", "sample-consensus-notes", "sample-northwind-handbook"}
    assert "sha256" not in docs[0]


def test_ask_returns_answer_with_citations_and_scores(client):
    res = client.post("/api/ask", json={"question": "What service credit applies if uptime drops below 95%?"}).json()
    assert "50%" in res["answer"]
    assert ("sample-helios-sla", 2) in {(c["doc_id"], c["page"]) for c in res["citations"]}
    src = res["sources"][0]
    assert src["bm25_rank"] is not None or src["vector_rank"] is not None
    assert set(res["timings_ms"]) == {"retrieve", "generate", "total"}


def test_live_mode_without_key_is_rejected(client):
    r = client.post("/api/ask", json={"question": "hello there", "mode": "live"})
    assert r.status_code == 400


def test_validation(client):
    assert client.post("/api/ask", json={"question": "x"}).status_code == 422
    assert client.post("/api/ask", json={"question": "valid", "top_k": 50}).status_code == 422


def test_page_endpoint(client):
    page = client.get("/api/documents/sample-consensus-notes/pages/3").json()
    assert "Raft" in page["text"] and page["pages"] == 4
    assert client.get("/api/documents/sample-consensus-notes/pages/99").status_code == 404


def test_upload_ingests_in_background_then_answers(client):
    body = b"Project Falcon launches on 14 March.\n\nThe Falcon budget is 2 million rupees."
    r = client.post("/api/documents", files={"file": ("falcon.txt", body, "text/plain")})
    assert r.status_code == 202
    job = wait_job(client, r.json()["id"])
    assert job["status"] == "done", job
    doc_id = job["result"]["id"]
    res = client.post("/api/ask", json={"question": "When does Project Falcon launch?", "doc_ids": [doc_id]}).json()
    assert "14 March" in res["answer"]
    assert client.delete(f"/api/documents/{doc_id}").status_code == 200


def test_upload_rejections(client):
    exe = {"file": ("x.exe", b"MZ", "application/octet-stream")}
    assert client.post("/api/documents", files=exe).status_code == 415
    assert client.post("/api/documents", files={"file": ("e.txt", b"", "text/plain")}).status_code == 400
    assert client.delete("/api/documents/sample-helios-sla").status_code == 403


def test_bad_pdf_job_fails_cleanly(client):
    r = client.post("/api/documents", files={"file": ("bad.pdf", b"%PDF-1.4 garbage", "application/pdf")})
    job = wait_job(client, r.json()["id"])
    assert job["status"] == "failed" and job["error"]


def test_evaluation_endpoints(client):
    assert client.get("/api/evals/latest").status_code == 404
    r = client.post("/api/evals", json={})
    assert r.status_code == 202
    assert wait_job(client, r.json()["id"])["status"] == "done"
    latest = client.get("/api/evals/latest").json()
    assert set(latest["modes"]) == {"bm25", "vector", "hybrid"}
    assert client.get("/api/evals").json()[0]["id"] == latest["id"]


def test_rate_limit(settings):
    with TestClient(create_app(dataclasses.replace(settings, ask_rate_per_min=2, load_samples=False))) as c:
        codes = [c.post("/api/ask", json={"question": "anything"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_uploads_can_be_disabled(settings):
    with TestClient(create_app(dataclasses.replace(settings, allow_uploads=False, load_samples=False))) as c:
        r = c.post("/api/documents", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 403
