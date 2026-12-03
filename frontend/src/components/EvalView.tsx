import { useEffect, useState } from "react";
import { api, waitForJob } from "../api";
import { ms, pct } from "../citations";
import type { EvalMetrics, EvalRun, Job, Mode, Retrieval } from "../types";
import { Chart, Check, Chevron, Cross, Spark } from "./Icons";

const MODES: Retrieval[] = ["bm25", "vector", "hybrid"];
const LABEL: Record<Retrieval, string> = { bm25: "BM25 (keywords)", vector: "Vector (embeddings)", hybrid: "Hybrid (RRF)" };

const ROWS: { key: keyof EvalMetrics; label: string; hint: string; kind: "pct" | "ms" | "num"; lowerBetter?: boolean }[] = [
  { key: "hit_at_1", label: "Hit@1", hint: "Right page ranked first", kind: "pct" },
  { key: "hit_at_k", label: "Hit@k", hint: "Right page anywhere in the top k", kind: "pct" },
  { key: "mrr", label: "MRR", hint: "Mean reciprocal rank of the right page", kind: "num" },
  { key: "answer_accuracy", label: "Answer accuracy", hint: "Answer contains every expected keyword", kind: "pct" },
  { key: "citation_precision", label: "Citation precision", hint: "Share of citations pointing at a correct page", kind: "pct" },
  { key: "abstention_accuracy", label: "Abstention", hint: "Declines questions the documents can't answer", kind: "pct" },
  { key: "search_ms_p95", label: "Search p95", hint: "95th percentile search latency", kind: "ms", lowerBetter: true },
];

function fmt(v: number | null, kind: "pct" | "ms" | "num") {
  if (v === null) return "n/a";
  return kind === "pct" ? pct(v, 1) : kind === "ms" ? ms(v) : v.toFixed(3);
}

interface Props {
  liveEnabled: boolean;
  accessCode: string;
  mode: Mode;
}

export function EvalView({ liveEnabled, accessCode, mode }: Props) {
  const [run, setRun] = useState<EvalRun | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<Retrieval>("hybrid");
  const [open, setOpen] = useState<string | null>(null);

  const load = () =>
    api
      .latestEval()
      .then(setRun)
      .catch(() => setRun(null));

  useEffect(() => {
    load();
    // Pick up an evaluation that is already running (the server runs one at startup).
    api.evalJobs().then((jobs) => {
      const running = jobs.find((j) => j.status === "queued" || j.status === "running");
      if (running) follow(running);
    });
  }, []);

  function follow(j: Job) {
    setJob(j);
    waitForJob(j.id, setJob).then((done) => {
      if (done.status === "failed") setError(done.error ?? "Evaluation failed");
      load();
      setTimeout(() => setJob(null), 600);
    });
  }

  async function start() {
    setError(null);
    try {
      const answerMode: Mode = mode === "live" && liveEnabled ? "live" : "demo";
      follow(await api.startEval({ answer_mode: answerMode, access_code: accessCode || undefined }));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const running = job && (job.status === "queued" || job.status === "running");
  const m = run?.modes.hybrid.metrics;

  return (
    <div className="eval">
      <div className="eval-head">
        <div>
          <h1>Evaluation</h1>
          <p className="muted">
            Every number below is measured by a fresh run of the evaluation harness over a labelled question set, comparing
            the three retrieval strategies on the same questions.
          </p>
        </div>
        <button className="btn primary" onClick={start} disabled={!!running}>
          {mode === "live" && liveEnabled ? <Spark /> : <Chart />}
          {running ? `Running… ${Math.round((job?.progress ?? 0) * 100)}%` : "Run evaluation"}
        </button>
      </div>
      {running && (
        <div className="progress big">
          <div style={{ width: `${Math.round((job?.progress ?? 0) * 100)}%` }} />
        </div>
      )}
      {error && <div className="alert">{error}</div>}

      {!run && !running && <div className="card empty">No evaluation yet. Click “Run evaluation”.</div>}

      {run && m && (
        <>
          <div className="run-meta muted small">
            <span>{run.dataset}</span>·<span>{run.n_questions} questions ({run.n_answerable} answerable)</span>·
            <span>top k = {run.k}</span>·<span>answers: {run.answer_mode === "live" ? "Claude" : "extractive (demo)"}</span>·
            <span>ran {new Date(run.created_at * 1000).toLocaleString()}</span>·<span>took {run.duration_s.toFixed(2)} s</span>
          </div>

          <div className="kpis">
            {[
              ["Hit@1", pct(m.hit_at_1, 1), "hybrid retrieval"],
              [`Hit@${run.k}`, pct(m.hit_at_k, 1), "right page in top k"],
              ["MRR", m.mrr.toFixed(3), "mean reciprocal rank"],
              ["Answer accuracy", pct(m.answer_accuracy, 1), "all keywords present"],
              ["Citation precision", pct(m.citation_precision, 1), "citations on a correct page"],
              ["Search p95", ms(m.search_ms_p95), "in-process latency"],
            ].map(([label, value, sub]) => (
              <div key={label} className="kpi card">
                <div className="kpi-label">{label}</div>
                <div className="kpi-value">{value}</div>
                <div className="muted small">{sub}</div>
              </div>
            ))}
          </div>

          <section className="card">
            <div className="panel-head">
              <h3>Retrieval strategies compared</h3>
              <span className="muted small">best value per row highlighted</span>
            </div>
            <div className="table-wrap">
              <table className="compare">
                <thead>
                  <tr>
                    <th>Metric</th>
                    {MODES.map((md) => (
                      <th key={md}>{LABEL[md]}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ROWS.map((row) => {
                    const vals = MODES.map((md) => run.modes[md].metrics[row.key] as number | null);
                    const nums = vals.filter((v): v is number => v !== null);
                    const best = nums.length ? (row.lowerBetter ? Math.min(...nums) : Math.max(...nums)) : null;
                    const scale = Math.max(...nums, 1e-9);
                    return (
                      <tr key={row.key}>
                        <td>
                          <div className="metric-name">{row.label}</div>
                          <div className="muted small">{row.hint}</div>
                        </td>
                        {vals.map((v, i) => (
                          <td key={MODES[i]} className={v !== null && v === best ? "best" : ""}>
                            <div className="cell-val">{fmt(v, row.kind)}</div>
                            {v !== null && (
                              <div className="minibar">
                                <div
                                  style={{
                                    width: `${row.kind === "ms" ? (v / scale) * 100 : Math.min(1, row.kind === "num" ? v : v) * 100}%`,
                                  }}
                                />
                              </div>
                            )}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card">
            <div className="panel-head">
              <h3>Per-question results</h3>
              <div className="seg small-seg">
                {MODES.map((md) => (
                  <button key={md} className={view === md ? "on" : ""} onClick={() => setView(md)}>
                    {md === "bm25" ? "BM25" : md === "vector" ? "Vector" : "Hybrid"}
                  </button>
                ))}
              </div>
            </div>
            <div className="table-wrap">
              <table className="questions">
                <thead>
                  <tr>
                    <th />
                    <th>ID</th>
                    <th>Question</th>
                    <th>Rank of right page</th>
                    <th>Answer</th>
                    <th>Citations</th>
                  </tr>
                </thead>
                <tbody>
                  {run.modes[view].questions.map((q) => {
                    const ok = q.answerable ? q.keywords_ok : !q.found;
                    return (
                      <FragmentRow
                        key={q.id}
                        open={open === q.id}
                        onToggle={() => setOpen(open === q.id ? null : q.id)}
                        cells={[
                          <span className="qid">{q.id}</span>,
                          <span>{q.question}</span>,
                          q.answerable ? (
                            <span className={`rank ${q.rank === 1 ? "r1" : q.rank ? "rk" : "miss"}`}>
                              {q.rank ? `#${q.rank}` : "not in top k"}
                            </span>
                          ) : (
                            <span className="muted small">unanswerable</span>
                          ),
                          <span className={`pass ${ok ? "yes" : "no"}`}>
                            {ok ? <Check width={14} height={14} /> : <Cross width={14} height={14} />}
                            {q.answerable ? (ok ? "correct" : "missed") : ok ? "declined" : "answered anyway"}
                          </span>,
                          q.answerable ? (
                            <span className="small">
                              {q.correct_citations}/{q.citations.length} on right page
                            </span>
                          ) : (
                            <span className="muted small">–</span>
                          ),
                        ]}
                        detail={
                          <div className="q-detail">
                            <div>
                              <b>Answer:</b> {q.answer}
                            </div>
                            {q.keywords.length > 0 && (
                              <div>
                                <b>Expected keywords:</b> {q.keywords.join(", ")} · <b>expected page:</b>{" "}
                                {q.expected.map((e) => e.page).join(", ")}
                              </div>
                            )}
                            <div className="muted small">
                              Retrieved: {q.retrieved.map((r) => `${r.doc_id.replace("sample-", "")} p.${r.page}`).join(" · ")}
                            </div>
                          </div>
                        }
                      />
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          <p className="muted small">{run.dataset_description}</p>
        </>
      )}
    </div>
  );
}

function FragmentRow({
  cells,
  detail,
  open,
  onToggle,
}: {
  cells: React.ReactNode[];
  detail: React.ReactNode;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr className={`q-row ${open ? "open" : ""}`} onClick={onToggle}>
        <td className="chev">
          <Chevron dir={open ? "down" : "right"} width={14} height={14} />
        </td>
        {cells.map((c, i) => (
          <td key={i}>{c}</td>
        ))}
      </tr>
      {open && (
        <tr className="q-detail-row">
          <td />
          <td colSpan={cells.length}>{detail}</td>
        </tr>
      )}
    </>
  );
}
