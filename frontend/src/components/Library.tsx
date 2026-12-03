import { useRef, useState } from "react";
import { api, waitForJob } from "../api";
import type { Doc, Job, ServerConfig } from "../types";
import { Check, FileIcon, Trash, Upload } from "./Icons";

interface Props {
  docs: Doc[];
  selected: Set<string>;
  onToggle: (id: string) => void;
  onSelectAll: (all: boolean) => void;
  onChanged: () => void;
  config: ServerConfig | null;
}

export function Library({ docs, selected, onToggle, onSelectAll, onChanged, config }: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  async function uploadFiles(files: FileList | null) {
    if (!files?.length) return;
    setError(null);
    for (const file of Array.from(files)) {
      try {
        const job = await api.upload(file);
        setJobs((js) => [job, ...js]);
        waitForJob(job.id, (j) => setJobs((js) => js.map((x) => (x.id === j.id ? j : x)))).then((j) => {
          if (j.status === "done") {
            onChanged();
            setTimeout(() => setJobs((js) => js.filter((x) => x.id !== j.id)), 2500);
          }
        });
      } catch (e) {
        setError(`${file.name}: ${(e as Error).message}`);
      }
    }
  }

  async function remove(doc: Doc) {
    try {
      await api.remove(doc.id);
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const allSelected = docs.length > 0 && docs.every((d) => selected.has(d.id));

  return (
    <aside className="library">
      <div className="panel-head">
        <h2>Library</h2>
        <button className="link-btn" onClick={() => onSelectAll(!allSelected)}>
          {allSelected ? "Clear" : "Select all"}
        </button>
      </div>
      <p className="muted small">
        Searching <b>{docs.filter((d) => selected.has(d.id)).length}</b> of {docs.length} documents
      </p>

      {config?.uploads_enabled && (
        <div
          className={`dropzone ${drag ? "drag" : ""}`}
          onClick={() => input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            uploadFiles(e.dataTransfer.files);
          }}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        >
          <Upload />
          <div>
            <b>Upload documents</b>
            <span className="muted small">PDF, TXT or MD, up to {config.max_upload_mb} MB</span>
          </div>
          <input
            ref={input}
            type="file"
            hidden
            multiple
            accept={config.accepted_types.join(",")}
            onChange={(e) => {
              uploadFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
      )}
      {error && <div className="alert small">{error}</div>}

      {jobs.map((j) => (
        <div key={j.id} className={`job ${j.status}`}>
          <div className="job-top">
            <span className="ellipsis">{j.label}</span>
            <span className="job-stage">{j.status === "failed" ? "failed" : j.stage}</span>
          </div>
          <div className="progress">
            <div style={{ width: `${Math.round(j.progress * 100)}%` }} />
          </div>
          {j.error && <div className="small bad-text">{j.error}</div>}
          {j.log.length > 0 && j.status !== "failed" && <div className="small muted">{j.log[j.log.length - 1]}</div>}
        </div>
      ))}

      <ul className="doc-list">
        {docs.map((d) => (
          <li key={d.id} className={selected.has(d.id) ? "on" : ""}>
            <button className="doc-check" onClick={() => onToggle(d.id)} aria-pressed={selected.has(d.id)}>
              <span className="box">{selected.has(d.id) && <Check width={13} height={13} />}</span>
              <FileIcon className="doc-icon" />
              <span className="doc-meta">
                <span className="doc-name" title={d.name}>
                  {d.name}
                </span>
                <span className="muted small">
                  {d.pages} {d.pages === 1 ? "page" : "pages"} · {d.chunks} chunks
                </span>
              </span>
            </button>
            {d.source === "sample" ? (
              <span className="tag">sample</span>
            ) : (
              <button className="icon-btn" title="Delete" onClick={() => remove(d)}>
                <Trash width={16} height={16} />
              </button>
            )}
          </li>
        ))}
      </ul>
    </aside>
  );
}
