import { API_BASE, parsePrSource, type PrSource } from "@/lib/api";

/** The gate refuses diffs over this size (fails closed) instead of gating a partial diff. */
export const GATE_LIMIT_BYTES = 128 * 1024;

/** Real public pull requests offered as quick picks. */
export const QUICK_PRS: ReadonlyArray<{ url: string; label: string; note: string }> = [
  { url: "https://github.com/fastapi/fastapi/pull/16802", label: "fastapi/fastapi#16802", note: "merged, clean" },
  { url: "https://github.com/fastapi/fastapi/pull/11560", label: "fastapi/fastapi#11560", note: "open, auth feature" },
  { url: "https://github.com/fastapi/fastapi/pull/16849", label: "fastapi/fastapi#16849", note: "dependabot bump" },
];

export type ParsedPrUrl = { ok: true; url: string; owner: string; repo: string; number: number } | { ok: false; hint: string };

const PR_RE = /^https?:\/\/(?:www\.)?github\.com\/([A-Za-z0-9_.-]{1,100})\/([A-Za-z0-9_.-]{1,100})\/pull\/([1-9]\d{0,8})(?:\/(?:files|commits|checks)?)?\/?(?:[?#].*)?$/;

/** Client-side mirror of the server rule: a github.com pull request URL and nothing else. */
export function parsePrUrl(input: string): ParsedPrUrl {
  const text = input.trim();
  if (!text) return { ok: false, hint: "Paste a GitHub pull request link." };
  if (/\s/.test(text)) return { ok: false, hint: "A link has no spaces. Paste one pull request URL." };
  const m = PR_RE.exec(text);
  if (!m) {
    if (!/^https?:\/\//i.test(text)) return { ok: false, hint: "Start with https://github.com/ and use the form owner/repo/pull/123." };
    if (!/^https?:\/\/(?:www\.)?github\.com\//i.test(text)) return { ok: false, hint: "Only github.com links are supported." };
    return { ok: false, hint: "Use a pull request link: https://github.com/owner/repo/pull/123." };
  }
  return { ok: true, url: `https://github.com/${m[1]}/${m[2]}/pull/${m[3]}`, owner: m[1], repo: m[2], number: Number(m[3]) };
}

/** GitHub web link for a validated source (built from checked parts, never from the server's url string). */
export const prHref = (s: Pick<PrSource, "owner" | "repo" | "number">) => `https://github.com/${s.owner}/${s.repo}/pull/${s.number}`;

export type PrMeta = {
  title: string;
  author: string;
  state: "open" | "closed" | "merged" | null;
  draft: boolean;
  additions: number | null;
  deletions: number | null;
  changed_files: number | null;
  commits: number | null;
  created_at: string | null;
  merged_at: string | null;
};
export type RateLimit = { limit: number; remaining: number; reset_epoch: number };
export type PrFetch = {
  source: PrSource;
  pr: PrMeta;
  diff: string;
  diff_bytes: number;
  cached: boolean;
  rate_limit: RateLimit | null;
};

export type GhError = {
  code: string;
  message: string;
  status: number | null;
  offline: boolean;
  reset_epoch: number | null;
  limit: number | null;
  diff_bytes: number | null;
  limit_bytes: number | null;
  changed_files: number | null;
  additions: number | null;
  deletions: number | null;
};

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === "string" && v.length > 0 ? v : null);

function parseRate(r: unknown): RateLimit | null {
  if (!isObj(r)) return null;
  const limit = num(r.limit);
  const remaining = num(r.remaining);
  const reset = num(r.reset_epoch);
  return limit !== null && remaining !== null && reset !== null ? { limit, remaining, reset_epoch: reset } : null;
}

export function parsePrFetch(raw: unknown): PrFetch | null {
  if (!isObj(raw) || typeof raw.diff !== "string") return null;
  const source = parsePrSource(raw.source);
  const p = raw.pr;
  if (!source || !isObj(p)) return null;
  const state = p.state === "open" || p.state === "closed" || p.state === "merged" ? p.state : null;
  return {
    source,
    pr: {
      title: typeof p.title === "string" ? p.title : "",
      author: typeof p.author === "string" ? p.author : "",
      state,
      draft: p.draft === true,
      additions: num(p.additions),
      deletions: num(p.deletions),
      changed_files: num(p.changed_files),
      commits: num(p.commits),
      created_at: str(p.created_at),
      merged_at: str(p.merged_at),
    },
    diff: raw.diff,
    diff_bytes: num(raw.diff_bytes) ?? new Blob([raw.diff]).size,
    cached: raw.cached === true,
    rate_limit: parseRate(raw.rate_limit),
  };
}

/** Build a GhError from an HTTP status and (maybe) a parsed `{error:{code,message,...}}` body. */
export function ghErrorFrom(status: number | null, raw: unknown, offline = false): GhError {
  const e = isObj(raw) && isObj(raw.error) ? raw.error : null;
  let code = e ? (str(e.code) ?? "unknown") : "unknown";
  if (!e) {
    if (offline || status === null) code = "offline";
    else if (status === 404) code = "unsupported"; // framework 404: this API build has no PR route
    else if (status === 422) code = "invalid_url";
    else if (status === 504) code = "timeout";
  }
  return {
    code,
    message: (e && str(e.message)) || (status ? `HTTP ${status}` : "API unreachable"),
    status,
    offline: offline || code === "offline",
    reset_epoch: e ? num(e.reset_epoch) : null,
    limit: e ? num(e.limit) : null,
    diff_bytes: e ? num(e.diff_bytes) : null,
    limit_bytes: e ? num(e.limit_bytes) : null,
    changed_files: e ? num(e.changed_files) : null,
    additions: e ? num(e.additions) : null,
    deletions: e ? num(e.deletions) : null,
  };
}

export type PrFetchCall = { ok: true; data: PrFetch } | { ok: false; error: GhError } | { aborted: true };

/** POST /v1/github/pr. Never throws. A deliberate abort resolves to `{ aborted: true }`. */
export async function fetchPr(url: string, signal: AbortSignal): Promise<PrFetchCall> {
  const timeoutCtl = new AbortController();
  const timer = setTimeout(() => timeoutCtl.abort(), 45_000);
  const onAbort = () => timeoutCtl.abort();
  signal.addEventListener("abort", onAbort);
  try {
    const res = await fetch(`${API_BASE}/v1/github/pr`, {
      method: "POST",
      cache: "no-store",
      signal: timeoutCtl.signal,
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    let raw: unknown = null;
    let parsed = false;
    try {
      raw = await res.json();
      parsed = true;
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) return { ok: false, error: ghErrorFrom(res.status, parsed ? raw : null, !parsed && res.status >= 500 && res.status !== 504) };
    const data = parsed ? parsePrFetch(raw) : null;
    if (!data) return { ok: false, error: { ...ghErrorFrom(res.status, null), code: "bad_shape", message: "unexpected response shape" } };
    return { ok: true, data };
  } catch {
    if (signal.aborted) return { aborted: true };
    if (timeoutCtl.signal.aborted) return { ok: false, error: { ...ghErrorFrom(504, null), message: "the request timed out" } };
    return { ok: false, error: ghErrorFrom(null, null, true) };
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", onAbort);
  }
}

export function formatKiB(bytes: number): string {
  return `${(bytes / 1024).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} KiB`;
}
