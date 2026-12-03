import numpy as np

from documind.retrieval.bm25 import BM25Index
from documind.retrieval.embedder import HashingEmbedder
from documind.retrieval.fusion import rrf
from documind.retrieval.vector import VectorIndex
from documind.text import tokenize


def build_bm25():
    idx = BM25Index()
    idx.add("a", tokenize("raft leader election uses randomized timeouts"))
    idx.add("b", tokenize("the leader replicates log entries to followers"))
    idx.add("c", tokenize("annual leave is 24 days per year"))
    return idx


def test_bm25_ranks_most_specific_match_first():
    idx = build_bm25()
    ranked = idx.search(tokenize("election timeout"))
    assert ranked[0][0] == "a"
    assert {c for c, _ in ranked} == {"a"}


def test_bm25_rare_terms_weigh_more():
    idx = build_bm25()
    assert idx.idf("elect") > idx.idf("lead")


def test_bm25_remove_cleans_postings():
    idx = build_bm25()
    idx.remove("c")
    assert len(idx) == 2 and "annual" not in idx.postings
    assert idx.search(tokenize("annual leave")) == []


def test_bm25_respects_allowed_filter():
    idx = build_bm25()
    assert [c for c, _ in idx.search(tokenize("leader"), allowed={"b"})] == ["b"]


def test_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder(256)
    v1, v2 = e.embed(["consensus algorithm"]), HashingEmbedder(256).embed(["consensus algorithm"])
    assert np.allclose(v1, v2)
    assert abs(float(np.linalg.norm(v1[0])) - 1.0) < 1e-5


def test_embedder_tolerates_typos_better_than_unrelated_text():
    e = HashingEmbedder(1024)
    q, typo, other = e.embed(["replication", "replicaton", "holiday allowance"])
    assert float(q @ typo) > 0.5 > float(q @ other)


def test_vector_index_search_and_remove():
    e = HashingEmbedder(512)
    idx = VectorIndex(512)
    texts = {"x": "raft leader election", "y": "paid annual leave days", "z": "service credit percentage"}
    idx.add(list(texts), e.embed(list(texts.values())))
    assert idx.search(e.embed(["leave days"])[0], k=1)[0][0] == "y"
    idx.remove(["y"])
    assert "y" not in [c for c, _ in idx.search(e.embed(["leave days"])[0], k=3)]
    assert [c for c, _ in idx.search(e.embed(["leader"])[0], k=3, allowed=["z"])] in (["z"], [])


def test_rrf_rewards_agreement_between_lists():
    fused = rrf([("a", 9.0), ("b", 5.0)], [("b", 0.9), ("c", 0.8)])
    assert fused[0].chunk_id == "b"
    assert fused[0].bm25_rank == 2 and fused[0].vector_rank == 1
    assert {f.chunk_id for f in fused} == {"a", "b", "c"}
