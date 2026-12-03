import type { Source } from "../types";

interface Props {
  sources: Source[];
  cited: Set<number>;
  active: string | null;
  onOpen: (s: Source) => void;
}

export function SourceList({ sources, cited, active, onOpen }: Props) {
  const max = Math.max(...sources.map((s) => s.score), 1e-9);
  return (
    <section className="card">
      <div className="panel-head">
        <h3>Retrieved passages</h3>
        <span className="muted small">ranked by fused score · BM25 rank · vector rank</span>
      </div>
      <ol className="sources">
        {sources.map((s) => (
          <li key={s.chunk_id} className={`${active === s.chunk_id ? "active" : ""}`}>
            <button className="source" onClick={() => onOpen(s)}>
              <div className="source-top">
                <span className={`cite static ${cited.has(s.n) ? "" : "dim"}`}>{s.n}</span>
                <span className="doc-name ellipsis">{s.doc_name}</span>
                <span className="page-no">p. {s.page}</span>
                <span className="grow" />
                <span className="rank-chip" title="Rank in the BM25 (keyword) list">
                  BM25 {s.bm25_rank ? `#${s.bm25_rank}` : "–"}
                </span>
                <span className="rank-chip vec" title="Rank in the vector (embedding) list">
                  Vec {s.vector_rank ? `#${s.vector_rank}` : "–"}
                </span>
              </div>
              <div className="scorebar">
                <div style={{ width: `${Math.max(4, (s.score / max) * 100)}%` }} />
              </div>
              <p className="snippet">{s.text}</p>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
