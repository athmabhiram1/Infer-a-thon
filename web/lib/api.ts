/**
 * Typed client for the BatonGate API. The browser only talks to same-origin
 * `/api/gate/*` (rewritten by next.config.ts to the real API). No CORS reliance.
 *
 * Every function returns a discriminated `ApiResult<T>` and NEVER throws.
 * Offline / unknown / unparsable => `{ ok: false }`. Callers render an em dash.
 *
 * Response shapes follow the running backend (src/api/main.py, src/sre/api.py)
 * and docs/API-CONTRACT.md. Endpoints the backend may not expose yet
 * (/v1/models, /v1/decisions, /v1/ledger/verify, /v1/evals/latest) are parsed
 * defensively: unknown fields become null, never invented values.
 */
import { asVerdict, type Verdict } from "./verdict";

export const API_BASE = "/api/gate";

export type ApiOk<T> = { ok: true; status: number; data: T };
export type ApiFail = {
  ok: false;
  /** HTTP status, null when the network request itself failed */
  status: number | null;
  /** true when the API could not be reached (or the proxy returned a non-JSON 5xx) */
  offline: boolean;
  error: string;
  /** parsed JSON body of the failed response when there was one (e.g. the 503 fail-closed GateVerdict) */
  body: unknown;
};
export type ApiResult<T> = ApiOk<T> | ApiFail;

// ---------------------------------------------------------------- helpers

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === "string" && v.length > 0 ? v : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const strArr = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

type ReqOpts = {
  method?: "GET" | "POST";
  json?: unknown;
  headers?: Record<string, string>;
  timeoutMs?: number;
};

/**
 * GETs are retried once when the proxy could not reach the API (network error or non-JSON 5xx, not a timeout).
 * The Next rewrite proxy occasionally reuses a keep-alive socket the API just closed (ECONNRESET / socket hang up);
 * without the retry one such blip flips the whole app to "API offline" until the next poll. POSTs are never retried.
 */
async function request<T>(path: string, parse: (raw: unknown) => T | null, opts: ReqOpts = {}): Promise<ApiResult<T>> {
  const r = await requestOnce(path, parse, opts);
  if (r.ok || !r.offline || (opts.method ?? "GET") !== "GET" || r.error === "request timed out") return r;
  return requestOnce(path, parse, opts);
}
async function requestOnce<T>(path: string, parse: (raw: unknown) => T | null, opts: ReqOpts = {}): Promise<ApiResult<T>> {
  const { method = "GET", json, headers = {}, timeoutMs = 10_000 } = opts;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method,
      cache: "no-store",
      signal: ctrl.signal,
      headers: { Accept: "application/json", ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: json !== undefined ? JSON.stringify(json) : undefined,
    });
    let raw: unknown = null;
    let parsedJson = false;
    try {
      raw = await res.json();
      parsedJson = true;
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) {
      const detail = isObj(raw) ? raw.detail : null;
      const error =
        typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail.map((d) => (isObj(d) && typeof d.msg === "string" ? d.msg : "invalid request")).join("; ")
            : `HTTP ${res.status}`;
      return { ok: false, status: res.status, offline: !parsedJson && res.status >= 500, error, body: parsedJson ? raw : null };
    }
    if (!parsedJson) return { ok: false, status: res.status, offline: false, error: "response was not JSON", body: null };
    const data = parse(raw);
    if (data === null) return { ok: false, status: res.status, offline: false, error: "unexpected response shape", body: raw };
    return { ok: true, status: res.status, data };
  } catch (e) {
    const aborted = e instanceof DOMException && e.name === "AbortError";
    return { ok: false, status: null, offline: true, error: aborted ? "request timed out" : "API unreachable", body: null };
  } finally {
    clearTimeout(timer);
  }
}

const rows = (raw: unknown, keys: string[]): unknown[] | null => {
  if (Array.isArray(raw)) return raw;
  if (isObj(raw)) for (const k of keys) if (Array.isArray(raw[k])) return raw[k] as unknown[];
  return null;
};

// ---------------------------------------------------------------- healthz

export type Health = {
  status: string;
  /** prewarm receipt present and valid */
  loaded: boolean;
  startup_id: string | null;
  prewarm_roles: string[];
  prewarm_models: string[];
  warm_ms: number | null;
};

export const getHealth = () =>
  request<Health>("/healthz", (r) =>
    isObj(r)
      ? {
          status: str(r.status) ?? "unknown",
          loaded: r.loaded === true,
          startup_id: str(r.startup_id),
          prewarm_roles: strArr(r.prewarm_roles),
          prewarm_models: strArr(r.prewarm_models),
          warm_ms: num(r.warm_ms),
        }
      : null,
  { timeoutMs: 4_000 });

// ---------------------------------------------------------------- gate verdicts

export type Metering = { calls?: Array<Obj> } & Obj;
export type Advisory = { merge_ready?: boolean | null; decision?: string | null; confidence?: number | null } & Obj;
export type Remediation = Obj; // proposal shape is owned by the cockpit page; proposal_id is the key it needs

/** Provenance of a gated diff fetched from a GitHub PR link. All fields are untrusted text; the shape is validated here. */
export type PrSource = {
  type: "github_pr";
  url: string;
  owner: string;
  repo: string;
  number: number;
  head_sha: string;
  base_ref: string | null;
  head_ref: string | null;
};

export function parsePrSource(r: unknown): PrSource | null {
  if (!isObj(r) || r.type !== "github_pr") return null;
  const owner = str(r.owner);
  const repo = str(r.repo);
  const number = num(r.number);
  const head_sha = str(r.head_sha);
  if (!owner || !repo || number === null || !head_sha) return null;
  // reject anything that is not a plain GitHub slug / integer / hex sha, so it is safe to put in a link
  if (!/^[A-Za-z0-9_.-]{1,100}$/.test(owner) || !/^[A-Za-z0-9_.-]{1,100}$/.test(repo)) return null;
  if (!Number.isInteger(number) || number < 1 || !/^[0-9a-fA-F]{7,64}$/.test(head_sha)) return null;
  return { type: "github_pr", url: str(r.url) ?? "", owner, repo, number, head_sha, base_ref: str(r.base_ref), head_ref: str(r.head_ref) };
}

export type GateVerdict = {
  verdict: Verdict;
  why: string[];
  tests_to_run: string[];
  owner_to_tag: string;
  evidence_id: string;
  served_by: string | null;
  cost_usd: number | null;
  metering: Metering | null;
  latency_ms: number;
  summary: string | null;
  advisory: Advisory | null;
  remediation: Remediation | null;
  /** present when the diff came from a GitHub PR link */
  source: PrSource | null;
};

export function parseGateVerdict(r: unknown): GateVerdict | null {
  if (!isObj(r)) return null;
  const verdict = asVerdict(r.verdict);
  if (!verdict) return null;
  return {
    verdict,
    why: strArr(r.why),
    tests_to_run: strArr(r.tests_to_run),
    owner_to_tag: typeof r.owner_to_tag === "string" ? r.owner_to_tag : "",
    evidence_id: typeof r.evidence_id === "string" ? r.evidence_id : "",
    served_by: str(r.served_by),
    cost_usd: num(r.cost_usd),
    metering: isObj(r.metering) ? (r.metering as Metering) : null,
    latency_ms: num(r.latency_ms) ?? 0,
    summary: str(r.summary),
    advisory: isObj(r.advisory) ? (r.advisory as Advisory) : null,
    remediation: isObj(r.remediation) ? r.remediation : null,
    source: parsePrSource(r.source),
  };
}

/** The fail-closed verdict the API returns inside a 503. null when the failure carried none. */
export function failClosedVerdict(r: ApiResult<GateVerdict>): GateVerdict | null {
  return r.ok ? null : parseGateVerdict(r.body);
}

export const postGate = (diff: string, budgetCents = 20) =>
  request<GateVerdict>("/gate", parseGateVerdict, { method: "POST", json: { diff, budget_cents: budgetCents }, timeoutMs: 120_000 });

export const postRecheck = (diff: string, proposalId: string, budgetCents = 20) =>
  request<GateVerdict>("/gate/recheck", parseGateVerdict, {
    method: "POST",
    json: { diff, proposal_id: proposalId, budget_cents: budgetCents },
    timeoutMs: 120_000,
  });

// ---------------------------------------------------------------- recent (in-memory ring, last 20)

export type RecentEntry = {
  id: string;
  verdict: Verdict | null;
  why: string[];
  served_by: string | null;
  cost: number | null;
  latency: number | null;
  metering: Metering | null;
  summary: string | null;
  advisory: Advisory | null;
  source: PrSource | null;
};

/** Oldest first, newest last (ring buffer order). */
export const getRecent = () =>
  request<RecentEntry[]>("/v1/_debug/recent", (r) => {
    const list = rows(r, ["requests"]);
    if (!list) return null;
    return list.filter(isObj).map((e) => ({
      id: str(e.id) ?? "",
      verdict: asVerdict(e.verdict),
      why: strArr(e.why),
      served_by: str(e.served_by),
      cost: num(e.cost),
      latency: num(e.latency),
      metering: isObj(e.metering) ? (e.metering as Metering) : null,
      summary: str(e.summary),
      advisory: isObj(e.advisory) ? (e.advisory as Advisory) : null,
      source: parsePrSource(e.source),
    }));
  });

// ---------------------------------------------------------------- models

export type ModelStatus = "loaded" | "not_observed" | "unknown";
export type ModelInfo = {
  id: string;
  /** "gate" = on the verdict path. Other group names pass through unchanged. */
  group: string | null;
  role: string | null;
  sie_call: string | null;
  purpose: string | null;
  code_path: string | null;
  status: ModelStatus;
  last_probed: string | null;
};

function modelStatus(e: Obj): ModelStatus {
  const s = str(e.status) ?? str(e.state);
  if (s === "loaded" || e.loaded === true) return "loaded";
  if (s === "not_observed" || s === "not observed") return "not_observed";
  return "unknown";
}

export const getModels = () =>
  request<ModelInfo[]>("/v1/models", (r) => {
    const list = rows(r, ["models", "data", "items"]);
    if (!list) return null;
    return list.filter(isObj).flatMap((e) => {
      const id = str(e.id) ?? str(e.model_id);
      if (!id) return [];
      return [
        {
          id,
          group: str(e.group),
          role: str(e.role),
          sie_call: str(e.sie_call) ?? str(e.call),
          purpose: str(e.purpose),
          code_path: str(e.code_path),
          status: modelStatus(e),
          last_probed: str(e.last_probed) ?? str(e.observed_at),
        },
      ];
    });
  });

// ---------------------------------------------------------------- decisions (hash-chained ledger)

export type DecisionRecord = {
  seq: number | null;
  ts: string | null;
  evidence_id: string;
  verdict: Verdict | null;
  why: string[];
  served_by: string | null;
  cost_usd: number | null;
  latency_ms: number | null;
  prev_hash: string | null;
  entry_hash: string | null;
  source?: PrSource | null;
  /** original object for "Copy bundle" and expandable JSON */
  raw: unknown;
};

export function parseDecision(raw: unknown): DecisionRecord | null {
  if (!isObj(raw)) return null;
  const e = isObj(raw.entry) ? raw.entry : raw;
  const evidence_id = str(e.evidence_id) ?? str(e.id) ?? str(raw.evidence_id) ?? str(raw.id);
  if (!evidence_id) return null;
  return {
    seq: num(raw.seq) ?? num(e.seq),
    ts: str(raw.ts) ?? str(e.ts) ?? str(raw.timestamp) ?? str(e.timestamp),
    evidence_id,
    verdict: asVerdict(e.verdict),
    why: strArr(e.why ?? e.reasons),
    served_by: str(e.served_by),
    cost_usd: num(e.cost_usd ?? e.cost),
    latency_ms: num(e.latency_ms ?? e.latency),
    prev_hash: str(raw.prev_hash) ?? str(e.prev_hash),
    entry_hash: str(raw.entry_hash) ?? str(raw.hash) ?? str(e.entry_hash),
    source: parsePrSource(raw.source ?? e.source),
    raw,
  };
}

export type DecisionsPage = { items: DecisionRecord[]; next_cursor: string | null; total: number | null };

/** Newest first. `cursor` is whatever the previous page returned as next_cursor. */
export const getDecisions = (opts: { limit?: number; cursor?: string | null } = {}) => {
  const q = new URLSearchParams();
  if (opts.limit) q.set("limit", String(opts.limit));
  if (opts.cursor) q.set("cursor", opts.cursor);
  const qs = q.toString();
  return request<DecisionsPage>(`/v1/decisions${qs ? `?${qs}` : ""}`, (r) => {
    const list = rows(r, ["decisions", "items", "entries", "data"]);
    if (!list) return null;
    const items = list.map(parseDecision).filter((d): d is DecisionRecord => d !== null);
    items.sort((a, b) => (b.seq ?? 0) - (a.seq ?? 0)); // stable no-op when seq is null
    return {
      items,
      next_cursor: isObj(r) ? (str(r.next_cursor) ?? str(r.cursor)) : null,
      total: isObj(r) ? num(r.total) : null,
    };
  });
};

export const getDecision = (id: string) => request<DecisionRecord>(`/v1/decisions/${encodeURIComponent(id)}`, parseDecision);

// ---------------------------------------------------------------- ledger verify

export type LedgerVerify = {
  valid: boolean;
  entries: number | null;
  head_hash: string | null;
  /** seq of the first broken link when valid is false */
  broken_at: number | null;
  reason: string | null;
};

export const getLedgerVerify = () =>
  request<LedgerVerify>("/v1/ledger/verify", (r) => {
    if (!isObj(r)) return null;
    const v = r.valid ?? r.chain_valid ?? r.ok;
    if (typeof v !== "boolean") return null;
    return {
      valid: v,
      entries: num(r.entries) ?? num(r.count),
      head_hash: str(r.head_hash) ?? str(r.head),
      broken_at: num(r.broken_at) ?? num(r.broken_seq) ?? num(r.first_bad_seq),
      reason: str(r.reason) ?? str(r.error),
    };
  });

// ---------------------------------------------------------------- evals

export type EvalRow = {
  id: string;
  set: string | null;
  expected: Verdict | null;
  actual: Verdict | null;
  match: boolean;
  latency_ms: number | null;
  cost_usd: number | null;
  why: string[];
};
export type EvalsLatest = {
  /** "live" | "offline" as reported by the report itself */
  mode: string | null;
  generated_utc: string | null;
  verdict_match: number | null;
  verdict_match_rate: number | null;
  n: number | null;
  p50_ms: number | null;
  p95_ms: number | null;
  cost: { metered_rows: number | null; unknown_rows: number | null; total_known: number | null };
  /** confusion[expected][actual] = count */
  confusion: Record<string, Record<string, number>>;
  rows: EvalRow[];
  rows_truncated: boolean;
};

export const getEvalsLatest = () =>
  request<EvalsLatest>("/v1/evals/latest", (r) => {
    if (!isObj(r)) return null;
    const lat = isObj(r.latency_ms) ? r.latency_ms : {};
    const cost = isObj(r.cost_usd) ? r.cost_usd : {};
    const conf: Record<string, Record<string, number>> = {};
    if (isObj(r.confusion_expected_by_actual)) {
      for (const [exp, row] of Object.entries(r.confusion_expected_by_actual)) {
        if (!isObj(row)) continue;
        conf[exp] = {};
        for (const [act, n] of Object.entries(row)) if (typeof n === "number") conf[exp][act] = n;
      }
    }
    const rowsRaw = Array.isArray(r.rows) ? r.rows.filter(isObj) : [];
    return {
      mode: str(r.mode),
      generated_utc: str(r.generated_utc),
      verdict_match: num(r.verdict_match),
      verdict_match_rate: num(r.verdict_match_rate),
      n: num(r.n),
      p50_ms: num(lat.p50),
      p95_ms: num(lat.p95),
      cost: { metered_rows: num(cost.metered_rows), unknown_rows: num(cost.unknown_rows), total_known: num(cost.total_known) },
      confusion: conf,
      rows: rowsRaw.map((e) => ({
        id: str(e.id) ?? "",
        set: str(e.set),
        expected: asVerdict(e.expected),
        actual: asVerdict(e.actual),
        match: e.match === true,
        latency_ms: num(e.latency_ms),
        cost_usd: num(e.cost_usd),
        why: strArr(e.why),
      })),
      rows_truncated: r.rows_truncated === true,
    };
  }, { timeoutMs: 15_000 });

// ---------------------------------------------------------------- SRE

export type SreVerdict = Verdict | "PARK";
export type SreFinding = { verdict?: string; missing_backend?: boolean } & Obj;
export type SreDryRun = { applied: boolean; actions: Array<{ action: string; value?: string; applied?: boolean }> };
export type SreCheck = { evidence_id: string; verdict: SreVerdict; findings: SreFinding[]; dry_run: SreDryRun };
export type SreYaml = { webhook_yaml: string; services_yaml: string; endpointslices_yaml: string };
export type SreApproval = { evidence_id: string; approver_id: string; approval_token: string; expires_in_seconds: number };
export type SreRegate = { evidence_id: string; verdict: SreVerdict; findings: SreFinding[] };

const sreVerdict = (v: unknown): SreVerdict | null => (v === "PARK" ? "PARK" : asVerdict(v));

export const postSreCheck = (y: SreYaml) =>
  request<SreCheck>("/sre/check", (r) => {
    if (!isObj(r)) return null;
    const verdict = sreVerdict(r.verdict);
    if (!verdict) return null;
    const dr = isObj(r.dry_run) ? r.dry_run : {};
    return {
      evidence_id: str(r.evidence_id) ?? "",
      verdict,
      findings: Array.isArray(r.findings) ? (r.findings.filter(isObj) as SreFinding[]) : [],
      dry_run: {
        applied: dr.applied === true,
        actions: Array.isArray(dr.actions) ? (dr.actions.filter(isObj) as SreDryRun["actions"]) : [],
      },
    };
  }, { method: "POST", json: y, timeoutMs: 30_000 });

/** Credentials are passed in per call from in-memory component state. Never stored here. */
export const postSreApprove = (evidenceId: string, approved: boolean, approverId: string, approverToken: string) =>
  request<SreApproval>("/sre/approve", (r) => {
    if (!isObj(r)) return null;
    const token = str(r.approval_token);
    const ttl = num(r.expires_in_seconds);
    if (!token || ttl === null) return null;
    return { evidence_id: str(r.evidence_id) ?? evidenceId, approver_id: str(r.approver_id) ?? "", approval_token: token, expires_in_seconds: ttl };
  }, {
    method: "POST",
    json: { evidence_id: evidenceId, approved },
    headers: { "X-Approver-ID": approverId, "X-Approver-Token": approverToken },
  });

export const postSreRegate = (y: SreYaml & { evidence_id: string }, approvalToken: string, approverId: string, approverToken: string) =>
  request<SreRegate>("/sre/re-gate", (r) => {
    if (!isObj(r)) return null;
    const verdict = sreVerdict(r.verdict);
    if (!verdict) return null;
    return {
      evidence_id: str(r.evidence_id) ?? y.evidence_id,
      verdict,
      findings: Array.isArray(r.findings) ? (r.findings.filter(isObj) as SreFinding[]) : [],
    };
  }, {
    method: "POST",
    json: y,
    headers: { "X-Approval-Token": approvalToken, "X-Approver-ID": approverId, "X-Approver-Token": approverToken },
    timeoutMs: 30_000,
  });

// ---------------------------------------------------------------- number helpers

/** Nearest-rank p95 over the known numbers. null when there are none. */
export function p95(values: ReadonlyArray<number | null | undefined>): number | null {
  const v = values.filter((x): x is number => typeof x === "number" && Number.isFinite(x)).sort((a, b) => a - b);
  if (v.length === 0) return null;
  return v[Math.min(v.length - 1, Math.ceil(0.95 * v.length) - 1)];
}

/** Sum of the known numbers; null when none are known (never 0 for "unknown"). */
export function sumKnown(values: ReadonlyArray<number | null | undefined>): number | null {
  const v = values.filter((x): x is number => typeof x === "number" && Number.isFinite(x));
  return v.length === 0 ? null : v.reduce((a, b) => a + b, 0);
}

/** USD cost. null/undefined => nullText ("not metered" by default). */
export function formatCost(usd: number | null | undefined, nullText = "not metered"): string {
  if (typeof usd !== "number" || !Number.isFinite(usd)) return nullText;
  if (usd === 0) return "$0.00";
  return `$${usd < 0.01 ? usd.toFixed(5) : usd.toFixed(4)}`;
}

/** Milliseconds with thin grouping, em dash when unknown. */
export function formatMs(ms: number | null | undefined): string {
  return typeof ms === "number" && Number.isFinite(ms) ? `${Math.round(ms).toLocaleString("en-US")} ms` : "\u2014";
}

/** First 8 + last 4 of a hash, em dash when unknown. */
export function shortHash(h: string | null | undefined): string {
  if (!h) return "\u2014";
  return h.length > 14 ? `${h.slice(0, 8)}\u2026${h.slice(-4)}` : h;
}
