/** Split an answer such as "Uptime is 99.95% [1][3]." into text and citation segments. */
export type Segment = { kind: "text"; text: string } | { kind: "cite"; n: number };

export function splitCitations(answer: string): Segment[] {
  const out: Segment[] = [];
  const re = /\[(\d+)\]/g;
  let last = 0;
  for (let m = re.exec(answer); m; m = re.exec(answer)) {
    if (m.index > last) out.push({ kind: "text", text: answer.slice(last, m.index) });
    out.push({ kind: "cite", n: Number(m[1]) });
    last = m.index + m[0].length;
  }
  if (last < answer.length) out.push({ kind: "text", text: answer.slice(last) });
  return out;
}

/** Character ranges of `needle` inside `page` (chunk text may differ from page text only in whitespace). */
export function findSpan(page: string, chunk: string, hintStart = 0): [number, number] | null {
  const at = page.indexOf(chunk, Math.max(0, hintStart - 5));
  if (at >= 0) return [at, at + chunk.length];
  const fallback = page.indexOf(chunk);
  return fallback >= 0 ? [fallback, fallback + chunk.length] : null;
}

export function pct(x: number | null | undefined, digits = 0): string {
  if (x === null || x === undefined) return "n/a";
  return `${(x * 100).toFixed(digits)}%`;
}

export function ms(x: number): string {
  if (x < 1) return `${x.toFixed(2)} ms`;
  if (x < 1000) return `${x.toFixed(x < 10 ? 1 : 0)} ms`;
  return `${(x / 1000).toFixed(1)} s`;
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
