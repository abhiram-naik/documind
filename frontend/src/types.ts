export type Mode = "demo" | "live";
export type Retrieval = "hybrid" | "bm25" | "vector";

export interface ServerConfig {
  version: string;
  live_enabled: boolean;
  live_needs_code: boolean;
  model: string;
  uploads_enabled: boolean;
  max_upload_mb: number;
  accepted_types: string[];
  top_k: number;
}

export interface Doc {
  id: string;
  name: string;
  kind: string;
  source: "sample" | "upload";
  pages: number;
  chunks: number;
  size_bytes: number;
  created_at: number;
}

export interface Job {
  id: string;
  kind: "ingest" | "eval";
  label: string;
  status: "queued" | "running" | "done" | "failed";
  stage: string;
  progress: number;
  error: string | null;
  result: unknown;
  log: string[];
}

export interface Source {
  n: number;
  chunk_id: string;
  doc_id: string;
  doc_name: string;
  page: number;
  text: string;
  start: number;
  end: number;
  score: number;
  bm25_rank: number | null;
  bm25_score: number | null;
  vector_rank: number | null;
  vector_score: number | null;
}

export interface AskResult {
  question: string;
  answer: string;
  found: boolean;
  mode: Mode;
  model: string;
  retrieval: Retrieval;
  citations: Source[];
  sources: Source[];
  timings_ms: { retrieve: number; generate: number; total: number };
  usage: { input_tokens: number; output_tokens: number };
  cached: boolean;
}

export interface PageText {
  doc_id: string;
  doc_name: string;
  page: number;
  pages: number;
  text: string;
}

export interface Stats {
  index: {
    chunks: number;
    documents: number;
    vocabulary: number;
    avg_chunk_terms: number;
    embedding: string;
    index_version: number;
  };
  cache: { entries: number; hits: number; misses: number; hit_rate: number };
  documents: number;
  pages: number;
  uptime_s: number;
}

export interface EvalMetrics {
  hit_at_1: number;
  hit_at_k: number;
  mrr: number;
  answer_accuracy: number;
  citation_precision: number;
  citation_hit: number;
  abstention_accuracy: number | null;
  false_abstention: number;
  search_ms_mean: number;
  search_ms_p95: number;
}

export interface EvalQuestion {
  id: string;
  question: string;
  answerable: boolean;
  expected: { doc_id: string | null; page: number }[];
  rank: number | null;
  retrieved: { doc_id: string; page: number }[];
  answer: string;
  found: boolean;
  keywords: string[];
  keywords_ok: boolean;
  citations: { doc_id: string; page: number }[];
  correct_citations: number;
  answer_ms: number;
}

export interface EvalRun {
  id: string;
  created_at: number;
  duration_s: number;
  dataset: string;
  dataset_description: string;
  k: number;
  answer_mode: Mode;
  n_questions: number;
  n_answerable: number;
  modes: Record<Retrieval, { metrics: EvalMetrics; questions: EvalQuestion[] }>;
}
