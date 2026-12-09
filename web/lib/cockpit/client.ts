import { API_BASE, parseGateVerdict, type ApiResult, type GateVerdict } from "@/lib/api";

/** Per-stage timing the API returns beside the verdict (response-only). lib/api.ts does not parse it, so it is read here. */
export type GateStage = { name: string; ms: number | null; status: "passed" | "failed" | "skipped" | "unknown" };
export type AgentColor = "GREEN" | "YELLOW" | "RED";
export type AgentStep = { step: number; tool: string; args: Record<string, unknown>; result_summary: string; ms: number | null };
/** Advisory agent loop result. Python's verdict is final; this never changes it. */
export type AgentLoop =
  | { skipped: string }
  | {
      model: string;
      trace: AgentStep[];
      agent_proposed: AgentColor | null;
      /** Independent Python recompute from tool evidence plus deterministic checks. */
      python_computed: AgentColor | null;
      /** The real final gate verdict (older payloads: null). */
      gate_verdict: AgentColor | null;
      recompute_matches_gate: boolean | null;
      /** "independent" or "echo_fallback"; null for older payloads. */
      reducer: string | null;
      reducer_reason: string | null;
      evidence_basis: string[];
      /** agent_proposed == python_computed. */
      agreement: boolean | null;
      citations: string[];
      latency_ms: number | null;
      suppressed: boolean;
      suppressed_reasons: string[];
    };
export type CockpitVerdict = GateVerdict & { stages: GateStage[] | null; agent_loop: AgentLoop | null; would_post: string | null; cache: GateCache | null };

/** Server-side re-gate cache for pr_url requests (same head_sha => no new SIE calls). */
export type GateCache = { hit: boolean; evidence_id?: string; head_sha?: string };

function parseCache(raw: unknown): GateCache | null {
  const c = raw && typeof raw === "object" ? (raw as Record<string, unknown>).cache : null;
  if (!c || typeof c !== "object") return null;
  const r = c as Record<string, unknown>;
  if (typeof r.hit !== "boolean") return null;
  return {
    hit: r.hit,
    evidence_id: typeof r.evidence_id === "string" ? r.evidence_id : undefined,
    head_sha: typeof r.head_sha === "string" ? r.head_sha : undefined,
  };
}

const COLORS = ["GREEN", "YELLOW", "RED"];
function color(x: unknown): AgentColor | null {
  return typeof x === "string" && COLORS.includes(x) ? (x as AgentColor) : null;
}
function num(x: unknown): number | null {
  return typeof x === "number" && Number.isFinite(x) ? x : null;
}
function strs(x: unknown): string[] {
  return Array.isArray(x) ? x.filter((c): c is string => typeof c === "string") : [];
}
function parseAgentLoop(raw: unknown): AgentLoop | null {
  const o0 = raw && typeof raw === "object" ? (raw as Record<string, unknown>).agent_loop : null;
  if (!o0 || typeof o0 !== "object" || Array.isArray(o0)) return null;
  const o = o0 as Record<string, unknown>;
  if (typeof o.skipped === "string") return { skipped: o.skipped };
  if (!Array.isArray(o.trace) && typeof o.model !== "string") return null;
  const trace: AgentStep[] = [];
  (Array.isArray(o.trace) ? o.trace : []).forEach((e, i) => {
    if (!e || typeof e !== "object") return;
    const s = e as Record<string, unknown>;
    if (typeof s.tool !== "string") return;
    trace.push({
      step: num(s.step) ?? i + 1,
      tool: s.tool,
      args: s.args && typeof s.args === "object" && !Array.isArray(s.args) ? (s.args as Record<string, unknown>) : {},
      result_summary: typeof s.result_summary === "string" ? s.result_summary : "",
      ms: num(s.ms),
    });
  });
  trace.sort((a, b) => a.step - b.step);
  return {
    model: typeof o.model === "string" ? o.model : "",
    trace,
    agent_proposed: color(o.agent_proposed),
    python_computed: color(o.python_computed),
    gate_verdict: color(o.gate_verdict),
    recompute_matches_gate: typeof o.recompute_matches_gate === "boolean" ? o.recompute_matches_gate : null,
    reducer: typeof o.reducer === "string" ? o.reducer : null,
    reducer_reason: typeof o.reducer_reason === "string" ? o.reducer_reason : null,
    evidence_basis: strs(o.evidence_basis),
    agreement: typeof o.agreement === "boolean" ? o.agreement : null,
    citations: strs(o.citations),
    latency_ms: num(o.latency_ms),
    suppressed: o.suppressed === true,
    suppressed_reasons: strs(o.suppressed_reasons),
  };
}

/** Dry-run PR comment markdown; absent or non-string means none. */
function parseWouldPost(raw: unknown): string | null {
  const w = raw && typeof raw === "object" ? (raw as Record<string, unknown>).would_post : null;
  return typeof w === "string" && w.length > 0 ? w : null;
}
function parseStages(raw: unknown): GateStage[] | null {
  const list = raw && typeof raw === "object" ? (raw as Record<string, unknown>).stages : null;
  if (!Array.isArray(list)) return null;
  const out: GateStage[] = [];
  for (const e of list) {
    if (!e || typeof e !== "object") continue;
    const o = e as Record<string, unknown>;
    if (typeof o.name !== "string") continue;
    const s = o.status;
    out.push({
      name: o.name,
      ms: typeof o.ms === "number" && Number.isFinite(o.ms) ? o.ms : null,
      status: s === "passed" || s === "failed" || s === "skipped" ? s : "unknown",
    });
  }
  return out.length > 0 ? out : null;
}

/** The verdict inside a failed (503) response body, if any. */
export function verdictFromBody(body: unknown): CockpitVerdict | null {
  const v = parseGateVerdict(body);
  return v ? { ...v, stages: parseStages(body), agent_loop: parseAgentLoop(body), would_post: parseWouldPost(body), cache: parseCache(body) } : null;
}

/**
 * Gate / recheck request with a caller-owned AbortSignal, so a rerun can cancel the run in flight.
 * lib/api.ts `postGate` has no signal parameter; this reuses its parser and keeps the same
 * ApiResult contract (never throws). A deliberate abort resolves to `{ aborted: true }`.
 */
export type GateCall = ApiResult<CockpitVerdict> | { aborted: true };

export type GateRequest =
  | { kind: "gate"; diff: string; budgetCents: number }
  /** gate a fetched GitHub PR: only the link is sent, the server re-fetches (cached) so provenance is server-verified. `diff` is kept client-side for re-check. */
  | { kind: "gate-pr"; prUrl: string; diff: string; budgetCents: number }
  | { kind: "recheck"; diff: string; budgetCents: number; proposalId: string };

export async function callGate(req: GateRequest, signal: AbortSignal): Promise<GateCall> {
  const path = req.kind === "recheck" ? "/gate/recheck" : "/gate";
  const json =
    req.kind === "gate"
      ? { diff: req.diff, budget_cents: req.budgetCents }
      : req.kind === "gate-pr"
        ? { pr_url: req.prUrl, budget_cents: req.budgetCents }
        : { diff: req.diff, proposal_id: req.proposalId, budget_cents: req.budgetCents };
  const timeout = setTimeout(() => timeoutCtl.abort(), 120_000);
  const timeoutCtl = new AbortController();
  const onAbort = () => timeoutCtl.abort();
  signal.addEventListener("abort", onAbort);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      cache: "no-store",
      signal: timeoutCtl.signal,
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(json),
    });
    let raw: unknown = null;
    let parsed = false;
    try {
      raw = await res.json();
      parsed = true;
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) {
      const detail = raw && typeof raw === "object" ? (raw as Record<string, unknown>).detail : null;
      const err = raw && typeof raw === "object" ? (raw as Record<string, unknown>).error : null;
      const errMsg = err && typeof err === "object" && typeof (err as Record<string, unknown>).message === "string" ? ((err as Record<string, unknown>).message as string) : null;
      const error =
        errMsg !== null
          ? errMsg
          : typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail
                .map((d) => {
                  const o = d as Record<string, unknown> | null;
                  const loc = Array.isArray(o?.loc) ? (o.loc as unknown[]).filter((x) => x !== "body").join(".") : "";
                  const msg = typeof o?.msg === "string" ? o.msg : "invalid request";
                  return loc ? `${loc}: ${msg}` : msg;
                })
                .join("; ")
            : `HTTP ${res.status}`;
      return { ok: false, status: res.status, offline: !parsed && res.status >= 500, error, body: parsed ? raw : null };
    }
    const base = parsed ? parseGateVerdict(raw) : null;
    const data = base ? { ...base, stages: parseStages(raw), agent_loop: parseAgentLoop(raw), would_post: parseWouldPost(raw), cache: parseCache(raw) } : null;
    if (!data) return { ok: false, status: res.status, offline: false, error: "unexpected response shape", body: raw };
    return { ok: true, status: res.status, data };
  } catch {
    if (signal.aborted) return { aborted: true };
    return { ok: false, status: null, offline: true, error: timeoutCtl.signal.aborted ? "request timed out" : "API unreachable", body: null };
  } finally {
    clearTimeout(timeout);
    signal.removeEventListener("abort", onAbort);
  }
}
