# DocuMind

**Ask questions about your PDFs and get answers with exact page citations.** Retrieval runs on a hybrid search
engine built from scratch: a BM25 inverted index and an embedding index, merged with Reciprocal Rank Fusion. A
built-in evaluation harness measures retrieval and answer quality on a labelled question set and shows the results
in a dashboard.

**Live demo:** https://documind-07rh.onrender.com (free tier: the first visit after a quiet period takes about a minute to wake up)

![Asking a question: the answer cites page 2, and the cited passage is highlighted in the page viewer](docs/ask.png)

## What it does

- **Upload** PDF, TXT or Markdown files (three sample PDFs are preloaded). Ingestion runs on a background worker
  pool, and the UI shows each stage: parsing, chunking, indexing.
- **Ask** a question. DocuMind retrieves the most relevant passages and writes an answer in which every sentence
  carries a `[n]` citation. Click a citation to open the page with the passage highlighted.
- **Compare retrieval strategies** (Hybrid, BM25 only, vectors only) on the same question, with each passage's rank
  in both lists shown.
- **Evaluate**: one click scores all three strategies on a labelled question set (Hit@1, Hit@k, MRR, answer
  accuracy, citation precision, abstention, latency) and shows per-question results.
- **Two answer modes**:
  - **Demo (default, free, no API key):** an extractive answerer quotes the best-matching sentences, so the live
    site works without any paid service.
  - **Live (Claude):** with `ANTHROPIC_API_KEY` set, Claude (`claude-opus-5-5`) writes the answer from the
    retrieved passages only, with inline citations. Citations that point at no real source are removed before
    they reach the UI.

## Architecture

```
 upload ─► worker pool ─► parse (pypdf) ─► clean (strip running headers/footers, de-hyphenate)
                                    │
                                    ▼
                       page-aware chunker (~90 words, 1-sentence overlap, never crosses a page)
                                    │
               ┌────────────────────┴────────────────────┐
               ▼                                          ▼
      BM25 inverted index                       hashed n-gram embeddings
      (incremental add/remove)                  (numpy matrix, cosine search)
               └───────────► Reciprocal Rank Fusion ◄─────┘
                                    │
             answer cache (LRU + TTL, keyed by index version)
                                    │
               ┌────────────────────┴───────────────────┐
               ▼                                         ▼
      extractive answerer (demo)              Claude answerer (live)
               └────────► answer + [n] citations ◄───────┘

 SQLite = source of truth (documents, pages, chunks, eval runs); in-memory indexes rebuilt from it at startup.
```

| Layer | Choices |
|---|---|
| API | FastAPI, Pydantic validation, per-IP rate limit, background job API (`/api/jobs/{id}`) |
| Ingestion | pypdf text extraction, boilerplate removal, page-aware sentence chunking, SHA-256 de-duplication |
| Retrieval | Own BM25 (Okapi, k1 = 1.2, b = 0.75), own embedder + vector index (numpy), RRF (k = 60) |
| Answers | Extractive (deterministic) or Claude via the Anthropic Python SDK |
| Storage | SQLite (WAL mode) |
| Frontend | React 19, TypeScript, Vite, hand-written CSS with light and dark themes |
| Quality | 53 backend tests (pytest), 5 frontend tests (Vitest), ruff, GitHub Actions on Python 3.11 to 3.13, Docker smoke test |

### Why build the search engine instead of using a vector database?

To show the engineering: the BM25 index, embedder, vector index and fusion are each under 120 lines and fully
tested. Each part sits behind a small interface (`Embedder.embed(texts) -> ndarray`, `VectorIndex.search`), so a
neural embedding model or a vector database could replace it without touching the rest.

The default embedder is **feature hashing of words, word pairs and character n-grams** into 1,024 dimensions. It
needs no model download and fits the 512 MB free hosting tier (the whole container uses about 105 MB of RAM). It
does not understand meaning the way a neural model does; what it adds over BM25 is tolerance for word variants and
typos. The evaluation dashboard makes that trade-off measurable instead of a claim.

## Evaluation

![Evaluation dashboard comparing BM25, vector and hybrid retrieval](docs/eval.png)

The question set (`documind/samples/eval_set.json`) has 31 hand-written questions over the three sample PDFs: 28
answerable ones, each labelled with the page that holds the answer and the words a correct answer must contain
(some reworded or misspelled on purpose), and 3 that the documents cannot answer.

One run on 2026-12-03, demo mode (extractive answers), top k = 5:

| Metric | BM25 | Vector | Hybrid |
|---|---|---|---|
| Hit@1 | 96.4% | 92.9% | 92.9% |
| Hit@5 | 100% | 100% | 100% |
| MRR | 0.982 | 0.964 | 0.964 |
| Answer accuracy | 96.4% | 92.9% | 96.4% |
| Citation precision | 88.9% | 88.6% | 88.9% |
| Abstention (declines unanswerable) | 0% | 33% | 33% |

Honest reading of these numbers:

- The sample corpus is small (12 pages, 25 chunks), so every strategy finds the right page in the top 5 and the
  differences come down to one or two questions. On this set, hybrid does not beat BM25 at rank 1. The value of the
  harness is that such claims get measured, and the same run works on a bigger corpus.
- The extractive demo answerer is weak at declining questions the documents can't answer: it quotes the closest
  sentence anyway. Live mode tells Claude to reply "I could not find an answer" in that case; run the evaluation in
  live mode to measure it.
- The numbers on the live site are recomputed on every run, so they can differ slightly from this table if the code
  changes.

## Run locally

Needs Python 3.11+ and Node 22.

```bash
# backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn documind.main:create_app --factory --reload    # http://localhost:8000/api/docs

# frontend (second terminal)
cd frontend && npm install && npm run dev               # http://localhost:5173
```

Optional live mode: `export ANTHROPIC_API_KEY=...` before starting the backend. All settings are listed in
`.env.example`.

Tests: `pytest` and `ruff check .` in the root, `npm test` and `npm run typecheck` in `frontend/`.

Docker: `docker build -t documind . && docker run -p 8000:8000 documind`, then open http://localhost:8000.

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/ask` | `{question, mode, retrieval, top_k, doc_ids}` → answer, citations, ranked sources, timings |
| `GET` | `/api/documents` | Library |
| `POST` | `/api/documents` | Upload a file; returns a job (202) |
| `DELETE` | `/api/documents/{id}` | Remove an uploaded document from storage and both indexes |
| `GET` | `/api/documents/{id}/pages/{n}` | Clean text of one page (for the citation viewer) |
| `GET` | `/api/jobs/{id}` | Stage and progress of an ingestion or evaluation job |
| `POST` | `/api/evals` | Start an evaluation run |
| `GET` | `/api/evals/latest` | Latest evaluation results |
| `GET` | `/api/stats` | Index size, vocabulary, cache hit rate |

Interactive docs at `/api/docs`.

## Project layout

```
documind/
  ingest.py          PDF/text extraction, cleaning, page-aware chunking
  text.py            tokenizer, stop words, light stemmer, sentence splitter
  retrieval/         bm25.py, embedder.py, vector.py, fusion.py (RRF)
  engine.py          keeps both indexes in step; search with doc filters
  answer/            extractive.py (demo), claude.py (live), citation clean-up
  evaluation.py      metrics harness
  jobs.py            worker pool with a bounded backlog
  cache.py           LRU + TTL cache
  store.py           SQLite persistence
  service.py         wires everything together
  main.py            FastAPI routes
  samples/           3 sample PDFs + labelled question set
frontend/src/        React app (Ask view, page viewer, evaluation dashboard)
scripts/             regenerates the sample PDFs
tests/               pytest suite
```

## Limitations and next steps

- Scanned PDFs (images only) are rejected; adding OCR (Tesseract) would cover them.
- Indexes are in memory and rebuilt from SQLite at startup, which is fast up to tens of thousands of chunks; beyond
  that, an approximate-nearest-neighbour index (HNSW) would replace exact search.
- On the free hosting tier the disk is temporary, so uploaded documents disappear when the service restarts.
- Live mode has been tested with a mocked Anthropic client, not against the real API in CI.

## License

MIT
