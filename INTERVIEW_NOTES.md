# DocuMind: interview notes

## 30-second pitch

DocuMind is a document question-answering system. You upload PDFs, ask a question, and get an answer where every
sentence cites the exact page it came from. I built the retrieval engine myself: a BM25 inverted index and an
embedding index whose results are merged with Reciprocal Rank Fusion. It has a background ingestion pipeline, an
answer cache, and an evaluation harness that compares the retrieval strategies with standard IR metrics. The
answer step can use Claude, or a free extractive mode so the public demo needs no API key.

## How a question flows through the system

1. `POST /api/ask` validates input (Pydantic) and checks a per-IP rate limit.
2. The answer cache is checked. The key includes the normalised question, options, document filter and the
   **index version**, so any upload or delete automatically invalidates old answers.
3. `SearchEngine.search` runs BM25 and vector search (top 50 each), then fuses them with RRF.
4. The top k chunks go to the answerer (extractive or Claude), which returns text with `[n]` markers.
5. Citations are cleaned (invalid numbers removed) and mapped back to document + page; timings are attached.

## Design decisions to talk about

**Page-aware chunking.** Chunks never cross a page boundary, so a citation always points at one page. Chunks are
packed sentence by sentence to about 90 words with a one-sentence overlap, so a fact split across a boundary still
appears whole in at least one chunk. Smaller chunks give more precise citations; larger ones give more context.

**Header/footer removal.** PDF text extraction includes running headers like "Report | page 3". I normalise digits
and drop any line that appears on 60% or more of pages. Otherwise those lines pollute every chunk.

**BM25.** Score = sum over query terms of IDF × tf·(k1+1) / (tf + k1·(1 − b + b·len/avg_len)). k1 controls term
frequency saturation, b controls length normalisation. The index is incremental: postings are a dict of
term → {chunk_id: tf}, so add and delete don't need a rebuild.

**Embeddings without a model.** Signed feature hashing (blake2b, stable across processes) of word stems, word
bigrams and character 3 to 5-grams, with sublinear weighting and L2 normalisation. Pros: no download, ~0.3 ms per
query, fits a 512 MB container. Cons: no real semantics ("vacation" does not match "annual leave"). The interface
lets a sentence-transformer replace it in one class.

**Why RRF instead of adding scores.** BM25 scores are unbounded and depend on the query; cosine scores are in
[-1, 1]. Adding them needs per-query calibration. RRF uses only ranks: score = Σ 1/(60 + rank). A chunk ranked
well by both lists rises to the top.

**Caching.** LRU with TTL behind a lock. Versioned keys avoid explicit invalidation logic. Hit rate is shown in
the UI.

**Background workers.** Parsing a large PDF can take seconds, so uploads return 202 with a job id and a thread pool
does the work. The backlog is bounded: when full, the API returns 429 instead of queueing forever. Threads (not
processes) are fine here because pypdf and numpy calls are short and the app is mostly I/O bound; with heavy CPU
work I would move ingestion to a process pool or a separate worker service with a real queue (Redis + RQ/Celery).

**Storage.** SQLite is the source of truth; indexes are rebuilt from it at startup. SHA-256 of the file
de-duplicates uploads.

**Grounding with Claude.** The prompt numbers the sources and requires a citation after every factual sentence,
and an exact "could not find" sentence when the sources don't contain the answer. The server removes citations
that point at no source, and handles refusals, rate limits and API errors with clear messages. Live mode on a
public deployment needs an access code so strangers can't spend the API credits.

## Evaluation (know these definitions)

- **Hit@k**: share of questions where a chunk from the right page is in the top k.
- **MRR**: mean of 1/rank of the first relevant result (0 if missing). Rewards ranking it first.
- **Answer accuracy**: every expected keyword appears in the answer (cheap, deterministic proxy; an LLM judge is
  the next step).
- **Citation precision**: share of citations that point at a correct page.
- **Abstention**: on unanswerable questions, did the system say it couldn't find the answer?

What the numbers showed (be honest about this, interviewers like it): on the small sample set all strategies get
100% Hit@5, and BM25 is slightly better at rank 1. The corpus is too small to separate them. The extractive
answerer rarely abstains (33%), which is exactly why the LLM mode exists. I also lowered vocabulary mismatches by
normalising numbers ("95.0%" vs "95%") after the harness showed a miss.

## Likely questions

- *How would you scale to millions of chunks?* Approximate nearest neighbour index (HNSW via FAISS or pgvector),
  sharded inverted index (or Elasticsearch/OpenSearch), ingestion workers behind a message queue, Postgres instead
  of SQLite, a shared cache (Redis).
- *How do you stop hallucinations?* Retrieval-only context, mandatory citations, server-side citation validation,
  explicit "not found" instruction, and measuring citation precision and abstention in evaluation.
- *Why not LangChain?* To understand and control every step; the pieces are small and tested. In production I'd
  still consider a library where it saves time.
- *What would you add next?* Neural embeddings and a cross-encoder re-ranker, an LLM-as-judge metric, streaming
  answers, OCR, user accounts with per-user libraries.
- *Thread safety?* The engine uses an RLock around index mutations and searches; SQLite access goes through one
  connection guarded by a lock; the cache has its own lock.

## Numbers to remember

- 3 sample PDFs, 12 pages, 25 chunks, about 490 index terms.
- Search latency well under 1 ms in-process (p95 about 0.3 ms for hybrid on the sample set).
- Container memory about 105 MB.
- 53 backend tests, 5 frontend tests, CI on Python 3.11, 3.12, 3.13 plus a Docker smoke test.
