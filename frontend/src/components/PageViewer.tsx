import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { findSpan } from "../citations";
import type { PageText, Source } from "../types";
import { Chevron, Close } from "./Icons";

interface Props {
  source: Source;
  onClose: () => void;
}

export function PageViewer({ source, onClose }: Props) {
  const [page, setPage] = useState(source.page);
  const [data, setData] = useState<PageText | null>(null);
  const [error, setError] = useState<string | null>(null);
  const mark = useRef<HTMLElement>(null);
  const paper = useRef<HTMLDivElement>(null);

  useEffect(() => setPage(source.page), [source]);
  useEffect(() => {
    let alive = true;
    setError(null);
    api
      .page(source.doc_id, page)
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError((e as Error).message));
    return () => {
      alive = false;
    };
  }, [source.doc_id, page]);
  useEffect(() => {
    // Scroll only the page panel (scrollIntoView would also scroll the whole window).
    const box = paper.current;
    const m = mark.current;
    if (box && m) box.scrollTo({ top: Math.max(0, m.offsetTop - box.clientHeight / 3), behavior: "smooth" });
  }, [data]);

  const span = data && page === source.page ? findSpan(data.text, source.text, source.start) : null;

  return (
    <aside className="viewer card">
      <div className="viewer-head">
        <div className="ellipsis">
          <div className="doc-name ellipsis">{source.doc_name}</div>
          <div className="muted small">
            Page {page}
            {data ? ` of ${data.pages}` : ""}
            {page === source.page ? " · cited passage highlighted" : ""}
          </div>
        </div>
        <div className="viewer-actions">
          <button className="icon-btn" disabled={page <= 1} onClick={() => setPage(page - 1)} title="Previous page">
            <Chevron dir="left" />
          </button>
          <button
            className="icon-btn"
            disabled={!data || page >= data.pages}
            onClick={() => setPage(page + 1)}
            title="Next page"
          >
            <Chevron />
          </button>
          <button className="icon-btn" onClick={onClose} title="Close">
            <Close />
          </button>
        </div>
      </div>
      <div className="page-paper" ref={paper}>
        {error && <div className="alert">{error}</div>}
        {data &&
          (span ? (
            <p>
              {data.text.slice(0, span[0])}
              <mark ref={mark}>{data.text.slice(span[0], span[1])}</mark>
              {data.text.slice(span[1])}
            </p>
          ) : (
            <p>{data.text}</p>
          ))}
      </div>
    </aside>
  );
}
