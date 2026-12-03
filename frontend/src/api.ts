import type { AskResult, Doc, EvalRun, Job, Mode, PageText, Retrieval, ServerConfig, Stats } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof body?.detail === "string" ? body.detail : `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return body as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  config: () => request<ServerConfig>("/api/config"),
  stats: () => request<Stats>("/api/stats"),
  documents: () => request<Doc[]>("/api/documents"),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Job>("/api/documents", { method: "POST", body: form });
  },
  remove: (id: string) => request<{ deleted: string }>(`/api/documents/${id}`, { method: "DELETE" }),
  page: (docId: string, page: number) => request<PageText>(`/api/documents/${docId}/pages/${page}`),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  ask: (body: {
    question: string;
    mode: Mode;
    retrieval: Retrieval;
    top_k: number;
    doc_ids: string[] | null;
    access_code?: string;
  }) => request<AskResult>("/api/ask", json(body)),
  latestEval: () => request<EvalRun>("/api/evals/latest"),
  startEval: (body: { answer_mode: Mode; access_code?: string }) => request<Job>("/api/evals", json(body)),
  evalJobs: () => request<Job[]>("/api/jobs?kind=eval"),
};

/** Poll a background job until it finishes. */
export async function waitForJob(id: string, onUpdate: (job: Job) => void, intervalMs = 400): Promise<Job> {
  for (;;) {
    const job = await api.job(id);
    onUpdate(job);
    if (job.status === "done" || job.status === "failed") return job;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}
