import pytest

from documind.answer import NOT_FOUND, normalise_citations
from documind.cache import TTLCache
from documind.evaluation import run_eval
from documind.ingest import IngestError
from documind.ratelimit import RateLimiter
from documind.service import DocuMind


def test_samples_are_indexed(dm):
    docs = dm.store.documents()
    assert len(docs) == 3 and all(d.source == "sample" for d in docs)
    assert dm.engine.stats()["chunks"] == sum(d.chunks for d in docs)


@pytest.mark.parametrize("mode", ["hybrid", "bm25", "vector"])
def test_search_finds_the_right_page(dm, mode):
    hits = dm.engine.search("random election timeout in Raft", k=3, mode=mode)
    assert (hits[0].chunk.doc_id, hits[0].chunk.page) == ("sample-consensus-notes", 3)


def test_extractive_answer_quotes_and_cites_correct_page(dm):
    res = dm.ask("How many days of paid annual leave do employees get?")
    assert "24 days" in res["answer"]
    assert res["citations"] and res["citations"][0]["page"] == 2
    assert "[1]" in res["answer"] or "[2]" in res["answer"]


def test_doc_filter_limits_sources(dm):
    res = dm.ask("leader election", doc_ids=["sample-northwind-handbook"])
    assert all(s["doc_id"] == "sample-northwind-handbook" for s in res["sources"])


def test_empty_filter_returns_not_found(dm):
    res = dm.ask("anything at all", doc_ids=[])
    assert res["answer"] == NOT_FOUND and res["sources"] == []


def test_answer_cache_hits_and_invalidates_on_new_document(dm):
    q = "What are the core collaboration hours?"
    assert dm.ask(q)["cached"] is False
    assert dm.ask(q)["cached"] is True
    dm.ingest("notes.txt", b"Core hours at another company are 9 to 5.")
    assert dm.ask(q)["cached"] is False


def test_duplicate_upload_is_deduplicated(dm):
    first = dm.ingest("a.txt", b"Quorum reads overlap quorum writes.")
    second = dm.ingest("copy.txt", b"Quorum reads overlap quorum writes.")
    assert first.id == second.id
    assert len(dm.store.documents()) == 4


def test_delete_removes_from_index(dm):
    doc = dm.ingest("pets.txt", b"The office cat is called Pixel and likes tuna.")
    assert dm.ask("What is the office cat called?")["citations"][0]["doc_id"] == doc.id
    dm.delete(doc.id)
    assert all(s["doc_id"] != doc.id for s in dm.ask("What is the office cat called?")["sources"])


def test_index_rebuilds_from_sqlite_on_restart(dm, settings):
    n = dm.engine.stats()["chunks"]
    dm.close()
    again = DocuMind(settings)
    assert again.engine.stats()["chunks"] == n
    assert again.ask("What is the daily meal allowance?")["citations"][0]["page"] == 3
    again.close()


def test_unsupported_and_empty_files(dm):
    with pytest.raises(IngestError):
        dm.ingest("image.png", b"\x89PNG")
    with pytest.raises(IngestError):
        dm.ingest("blank.txt", b"   \n  ")


def test_normalise_citations():
    text, cited = normalise_citations("A [2]. B [1, 3]. C [9].", n_sources=3)
    assert text == "A [2]. B [1][3]. C ."
    assert cited == [2, 1, 3]


def test_ttl_cache_expiry_and_lru():
    now = [0.0]
    c = TTLCache(maxsize=2, ttl_s=10, clock=lambda: now[0])
    c.set("a", 1)
    c.set("b", 2)
    c.get("a")
    c.set("c", 3)  # evicts b, the least recently used
    assert c.get("b") is None and c.get("a") == 1
    now[0] = 11
    assert c.get("a") is None
    assert c.stats()["hits"] == 2


def test_rate_limiter():
    now = [0.0]
    r = RateLimiter(2, clock=lambda: now[0])
    assert r.allow("ip") and r.allow("ip") and not r.allow("ip")
    now[0] = 61
    assert r.allow("ip")


def test_evaluation_reports_all_modes(dm):
    result = run_eval(dm)
    assert set(result["modes"]) == {"bm25", "vector", "hybrid"}
    m = result["modes"]["hybrid"]["metrics"]
    for key in ("hit_at_1", "hit_at_k", "mrr", "answer_accuracy", "citation_precision"):
        assert 0.0 <= m[key] <= 1.0
    # Loose floor so a retrieval regression fails CI, without pinning exact numbers.
    assert m["hit_at_k"] >= 0.8
    assert len(result["modes"]["hybrid"]["questions"]) == result["n_questions"]
