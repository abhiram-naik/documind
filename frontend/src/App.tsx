import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { AnswerCard } from "./components/AnswerCard";
import { EvalView } from "./components/EvalView";
import { Chart, Github, Layers, Logo, Search, Spark } from "./components/Icons";
import { Library } from "./components/Library";
import { PageViewer } from "./components/PageViewer";
import { SourceList } from "./components/SourceList";
import type { AskResult, Doc, Mode, Retrieval, ServerConfig, Source, Stats } from "./types";

const SUGGESTIONS = [
  "What service credit applies if uptime drops below 95%?",
  "What is the typical range for the Raft election timeout?",
  "How many days of paid annual leave do employees get?",
  "What does PACELC add to the CAP theorem?",
  "How soon must a lost laptop be reported?",
  "How quickly does Enterprise support respond to a Severity 1 incident?",
];

const RETRIEVAL: { id: Retrieval; label: string; hint: string }[] = [
  { id: "hybrid", label: "Hybrid", hint: "BM25 + vectors merged with Reciprocal Rank Fusion" },
  { id: "bm25", label: "BM25", hint: "Keyword search over the inverted index" },
  { id: "vector", label: "Vector", hint: "Cosine similarity over hashed n-gram embeddings" },
];

export default function App() {
  const [tab, setTab] = useState<"ask" | "eval">(() => (location.hash === "#eval" ? "eval" : "ask"));
  const [config, setConfig] = useState<ServerConfig | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [mode, setMode] = useState<Mode>("demo");
  const [accessCode, setAccessCode] = useState("");
  const [retrieval, setRetrieval] = useState<Retrieval>("hybrid");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [viewing, setViewing] = useState<Source | null>(null);

  const refresh = useCallback(async () => {
    const [d, s] = await Promise.all([api.documents(), api.stats()]);
    setDocs((prev) => {
      // Newly added documents start selected; keep the user's choices for existing ones.
      const known = new Set(prev.map((x) => x.id));
      setSelected((sel) => {
        const next = new Set([...sel].filter((id) => d.some((x) => x.id === id)));
        d.forEach((x) => !known.has(x.id) && next.add(x.id));
        return next;
      });
      return d;
    });
    setStats(s);
  }, []);

  useEffect(() => {
    api.config().then(setConfig).catch(() => setError("Could not reach the server."));
    refresh().catch(() => undefined);
  }, [refresh]);

  useEffect(() => {
    history.replaceState(null, "", tab === "eval" ? "#eval" : "#");
  }, [tab]);

  async function ask(q = question) {
    const text = q.trim();
    if (text.length < 2 || busy) return;
    setQuestion(text);
    setBusy(true);
    setError(null);
    try {
      const allSelected = docs.every((d) => selected.has(d.id));
      const res = await api.ask({
        question: text,
        mode,
        retrieval,
        top_k: config?.top_k ?? 5,
        doc_ids: allSelected ? null : [...selected],
        access_code: accessCode || undefined,
      });
      setResult(res);
      setViewing(res.citations[0] ?? null);
      api.stats().then(setStats).catch(() => undefined);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const cited = useMemo(() => new Set(result?.citations.map((c) => c.n) ?? []), [result]);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <Logo />
          <div>
            <div className="brand-name">DocuMind</div>
            <div className="brand-sub">Document Q&amp;A with page-level citations</div>
          </div>
        </div>
        <nav className="tabs">
          <button className={tab === "ask" ? "on" : ""} onClick={() => setTab("ask")}>
            <Search width={16} height={16} /> Ask
          </button>
          <button className={tab === "eval" ? "on" : ""} onClick={() => setTab("eval")}>
            <Chart width={16} height={16} /> Evaluation
          </button>
        </nav>
        <div className="top-right">
          {stats && (
            <span className="stat-pill" title={`${stats.index.embedding} · vocabulary ${stats.index.vocabulary} terms`}>
              <Layers width={14} height={14} /> {stats.index.chunks} chunks · {stats.documents} docs · cache{" "}
              {Math.round(stats.cache.hit_rate * 100)}%
            </span>
          )}
          <div className="seg" role="group" aria-label="Answer mode">
            <button className={mode === "demo" ? "on" : ""} onClick={() => setMode("demo")}>
              Demo
            </button>
            <button
              className={mode === "live" ? "on" : ""}
              disabled={!config?.live_enabled}
              title={config?.live_enabled ? `Answers written by ${config.model}` : "Add ANTHROPIC_API_KEY on the server to enable"}
              onClick={() => setMode("live")}
            >
              <Spark width={14} height={14} /> Live (Claude)
            </button>
          </div>
          <a className="icon-btn" href="https://github.com/abhiram-naik/documind" target="_blank" rel="noreferrer" title="Source code">
            <Github />
          </a>
        </div>
      </header>

      {tab === "eval" ? (
        <main className="eval-main">
          <EvalView liveEnabled={!!config?.live_enabled} accessCode={accessCode} mode={mode} />
        </main>
      ) : (
        <div className={`workspace ${viewing ? "with-viewer" : ""}`}>
          <Library
            docs={docs}
            selected={selected}
            config={config}
            onChanged={refresh}
            onToggle={(id) =>
              setSelected((s) => {
                const n = new Set(s);
                if (n.has(id)) n.delete(id);
                else n.add(id);
                return n;
              })
            }
            onSelectAll={(all) => setSelected(all ? new Set(docs.map((d) => d.id)) : new Set())}
          />

          <main className="center">
            <form
              className="askbox card"
              onSubmit={(e) => {
                e.preventDefault();
                ask();
              }}
            >
              <div className="ask-input">
                <Search className="ask-icon" />
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question about your documents…"
                  maxLength={1000}
                  aria-label="Question"
                />
                <button className="btn primary" disabled={busy || question.trim().length < 2}>
                  {busy ? <span className="spinner" /> : "Ask"}
                </button>
              </div>
              <div className="ask-options">
                <div className="seg small-seg" role="group" aria-label="Retrieval strategy">
                  {RETRIEVAL.map((r) => (
                    <button type="button" key={r.id} title={r.hint} className={retrieval === r.id ? "on" : ""} onClick={() => setRetrieval(r.id)}>
                      {r.label}
                    </button>
                  ))}
                </div>
                <span className="muted small">{RETRIEVAL.find((r) => r.id === retrieval)?.hint}</span>
                {mode === "live" && config?.live_needs_code && (
                  <input
                    className="code-input"
                    type="password"
                    placeholder="Access code"
                    value={accessCode}
                    onChange={(e) => setAccessCode(e.target.value)}
                  />
                )}
              </div>
            </form>

            {error && <div className="alert">{error}</div>}

            {!result && (
              <section className="welcome">
                <h1>
                  Ask your documents. <span className="grad">Get answers you can verify.</span>
                </h1>
                <p className="muted">
                  Every answer cites the exact page it came from. Search runs on a hybrid engine built from scratch: a BM25
                  inverted index and an embedding index, merged with Reciprocal Rank Fusion. Three sample PDFs are loaded;
                  upload your own on the left.
                </p>
                <div className="suggestions">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} className="suggestion" onClick={() => ask(s)}>
                      {s}
                    </button>
                  ))}
                </div>
                <div className="pipeline">
                  {["Parse PDF pages", "Clean + chunk per page", "BM25 + embedding index", "Hybrid retrieval (RRF)", "Answer with [n] citations"].map(
                    (step, i) => (
                      <div key={step} className="pipe-step">
                        <span className="pipe-n">{i + 1}</span>
                        {step}
                      </div>
                    ),
                  )}
                </div>
              </section>
            )}

            {result && (
              <>
                <AnswerCard result={result} onCite={setViewing} active={viewing?.chunk_id ?? null} />
                {result.sources.length > 0 && (
                  <SourceList sources={result.sources} cited={cited} active={viewing?.chunk_id ?? null} onOpen={setViewing} />
                )}
              </>
            )}
          </main>

          {viewing && <PageViewer source={viewing} onClose={() => setViewing(null)} />}
        </div>
      )}
    </div>
  );
}
