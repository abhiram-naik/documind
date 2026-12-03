"""Evaluation harness: scores retrieval and answers against a labelled question set.

Retrieval metrics (answerable questions only), for each retrieval mode:
  hit@1, hit@k  - a chunk from the right document and page is ranked first / in the top k
  MRR           - mean of 1 / rank of the first relevant chunk (0 if none in the top k)
  latency       - mean and p95 search time
Answer metrics:
  answer accuracy     - every expected keyword appears in the answer
  citation precision  - share of all citations that point at a correct page
  citation hit        - at least one citation points at a correct page
  abstention accuracy - on unanswerable questions, the system says it could not find the answer
Every number is computed from a fresh run; nothing is cached or hard-coded.
"""

from __future__ import annotations

import json
import statistics
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from .engine import RetrievalMode

DATASET = Path(__file__).resolve().parent / "samples" / "eval_set.json"
MODES: tuple[RetrievalMode, ...] = ("bm25", "vector", "hybrid")


def load_dataset(path: Path = DATASET) -> dict:
    return json.loads(path.read_text())


def _norm(s: str) -> str:
    return " ".join(s.lower().replace(" ", " ").split())


def _p95(xs: list[float]) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]


def run_eval(dm, modes: tuple[RetrievalMode, ...] = MODES, k: int = 5, answer_mode: str = "demo",
             dataset: dict | None = None, progress: Callable[[float, str], None] | None = None) -> dict:
    data = dataset or load_dataset()
    questions = data["questions"]
    sample_ids = [d.id for d in dm.store.documents() if d.source == "sample"]
    total = len(questions) * len(modes)
    done = 0
    t_start = time.time()
    by_mode = {}
    for mode in modes:
        rows, search_ms = [], []
        for q in questions:
            expected_doc = f"sample-{q['doc']}" if q["doc"] else None
            relevant = {(expected_doc, p) for p in q["pages"]}
            t0 = time.perf_counter()
            hits = dm.engine.search(q["question"], k=k, mode=mode, doc_ids=sample_ids)
            search_ms.append(1000 * (time.perf_counter() - t0))
            rank = next((i for i, h in enumerate(hits, 1) if (h.chunk.doc_id, h.chunk.page) in relevant), None)

            res = dm.ask(q["question"], mode=answer_mode, retrieval=mode, top_k=k, doc_ids=sample_ids, use_cache=False)
            cited = [(c["doc_id"], c["page"]) for c in res["citations"]]
            correct_cites = sum(1 for c in cited if c in relevant)
            answer = _norm(res["answer"])
            rows.append({
                "id": q["id"],
                "question": q["question"],
                "answerable": bool(relevant),
                "expected": [{"doc_id": expected_doc, "page": p} for p in q["pages"]],
                "rank": rank,
                "retrieved": [{"doc_id": h.chunk.doc_id, "page": h.chunk.page} for h in hits],
                "answer": res["answer"],
                "found": res["found"],
                "keywords": q["keywords"],
                "keywords_ok": bool(relevant) and all(_norm(kw) in answer for kw in q["keywords"]),
                "citations": [{"doc_id": d, "page": p} for d, p in cited],
                "correct_citations": correct_cites,
                "answer_ms": res["timings_ms"]["generate"],
            })
            done += 1
            if progress:
                progress(done / total, f"{mode}: {q['id']}")
        by_mode[mode] = {"metrics": _metrics(rows, search_ms, k), "questions": rows}

    return {
        "id": uuid.uuid4().hex[:10],
        "created_at": t_start,
        "duration_s": round(time.time() - t_start, 3),
        "dataset": data["name"],
        "dataset_description": data.get("description", ""),
        "k": k,
        "answer_mode": answer_mode,
        "n_questions": len(questions),
        "n_answerable": sum(1 for q in questions if q["pages"]),
        "modes": by_mode,
    }


def _metrics(rows: list[dict], search_ms: list[float], k: int) -> dict:
    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    n = len(ans) or 1
    all_cites = sum(len(r["citations"]) for r in ans)
    return {
        "hit_at_1": round(sum(1 for r in ans if r["rank"] == 1) / n, 4),
        f"hit_at_{k}": round(sum(1 for r in ans if r["rank"]) / n, 4),
        "hit_at_k": round(sum(1 for r in ans if r["rank"]) / n, 4),
        "mrr": round(sum(1 / r["rank"] for r in ans if r["rank"]) / n, 4),
        "answer_accuracy": round(sum(1 for r in ans if r["keywords_ok"]) / n, 4),
        "citation_precision": round(sum(r["correct_citations"] for r in ans) / all_cites, 4) if all_cites else 0.0,
        "citation_hit": round(sum(1 for r in ans if r["correct_citations"]) / n, 4),
        "abstention_accuracy": round(sum(1 for r in unans if not r["found"]) / len(unans), 4) if unans else None,
        "false_abstention": round(sum(1 for r in ans if not r["found"]) / n, 4),
        "search_ms_mean": round(statistics.fmean(search_ms), 3) if search_ms else 0.0,
        "search_ms_p95": round(_p95(search_ms), 3),
    }
