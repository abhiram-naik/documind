import { ms, splitCitations } from "../citations";
import type { AskResult, Source } from "../types";
import { Bolt, Layers, Spark } from "./Icons";

interface Props {
  result: AskResult;
  onCite: (s: Source) => void;
  active: string | null;
}

export function AnswerCard({ result, onCite, active }: Props) {
  const byN = new Map(result.sources.map((s) => [s.n, s]));
  return (
    <section className="card answer-card">
      <div className="answer-q">{result.question}</div>
      <div className={`answer-text ${result.found ? "" : "not-found"}`}>
        {splitCitations(result.answer).map((seg, i) => {
          if (seg.kind === "text") return <span key={i}>{seg.text}</span>;
          const src = byN.get(seg.n);
          if (!src) return null;
          return (
            <button
              key={i}
              className={`cite ${active === src.chunk_id ? "active" : ""}`}
              onClick={() => onCite(src)}
              title={`${src.doc_name}, page ${src.page}`}
            >
              {seg.n}
            </button>
          );
        })}
      </div>

      {result.citations.length > 0 && (
        <div className="cited-row">
          {result.citations.map((c) => (
            <button key={c.n} className="cited-pill" onClick={() => onCite(c)}>
              <span className="cite static">{c.n}</span>
              <span className="ellipsis">{c.doc_name}</span>
              <span className="page-no">p. {c.page}</span>
            </button>
          ))}
        </div>
      )}

      <div className="answer-meta">
        <span className={`badge ${result.mode === "live" ? "live" : ""}`}>
          {result.mode === "live" ? <Spark width={13} height={13} /> : <Layers width={13} height={13} />}
          {result.mode === "live" ? result.model : "Extractive (demo)"}
        </span>
        <span className="badge">{result.retrieval === "bm25" ? "BM25" : result.retrieval === "vector" ? "Vector" : "Hybrid RRF"}</span>
        <span className="meta-item">retrieve {ms(result.timings_ms.retrieve)}</span>
        <span className="meta-item">generate {ms(result.timings_ms.generate)}</span>
        {result.usage.input_tokens > 0 && (
          <span className="meta-item">
            {result.usage.input_tokens.toLocaleString()} in / {result.usage.output_tokens.toLocaleString()} out tokens
          </span>
        )}
        {result.cached && (
          <span className="badge ok">
            <Bolt width={13} height={13} /> cache hit
          </span>
        )}
      </div>
    </section>
  );
}
