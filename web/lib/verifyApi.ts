/**
 * Client for the ledger-backed verification endpoints. Never throws.
 * Browser calls go through the same-origin proxy: /api/gate/* -> API.
 */
import { apiGet, isObj, str } from "@/components/ledger/http";
import { fetchDecisions, type Decision } from "@/components/ledger/ledgerApi";

export type CheckStatus = "pass" | "fail" | "warn" | "skip";
export type ApiCheck = { id: string; label: string; status: CheckStatus; detail: string };
export type ApiVerify = {
  pass: boolean;
  kind: string;
  verified_against: string | null;
  checks: ApiCheck[];
  summary: string;
};
export type VerifyCall =
  | { ok: true; data: ApiVerify }
  | { ok: false; reason: "offline" | "rate-limit" | "too-large" | "bad-json" | "error"; message: string };

export type ParseResult = { ok: true; value: Record<string, unknown> } | { ok: false; message: string };

/** Strip a UTF-8 BOM, trim, parse. Objects only. Errors carry line/column. */
export function parseInput(raw: string): ParseResult {
  const text = raw.replace(/^\uFEFF+/, "").trim();
  if (text === "") return { ok: false, message: "Nothing to verify. Paste or load some JSON first." };
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch (e) {
    const msg = (e as Error).message || "parse error";
    const pos = errorOffset(text);
    if (pos !== null) {
      const before = text.slice(0, pos).split("\n");
      return { ok: false, message: `Not valid JSON at line ${before.length}, column ${before[before.length - 1].length + 1}. ${msg}` };
    }
    return { ok: false, message: `Not valid JSON. ${msg}` };
  }
  if (Array.isArray(value)) return { ok: false, message: "Expected a JSON object (a bundle or run evidence), but found an array." };
  if (value === null || typeof value !== "object") {
    return { ok: false, message: `Expected a JSON object (a bundle or run evidence), but found ${value === null ? "null" : typeof value}.` };
  }
  return { ok: true, value: value as Record<string, unknown> };
}

/** Offset of the first JSON syntax error (engines differ in whether their message has one). */
function errorOffset(s: string): number | null {
  let i = 0;
  const ws = () => {
    while (i < s.length && /\s/.test(s[i])) i++;
  };
  const fail = (): never => {
    throw i;
  };
  const str = (): void => {
    i++;
    while (i < s.length && s[i] !== '"') {
      if (s[i] === "\\") i++;
      else if (s[i] === "\n") fail();
      i++;
    }
    if (s[i] !== '"') fail();
    i++;
  };
  const value = (): void => {
    ws();
    const ch = s[i];
    if (ch === "{") {
      i++;
      ws();
      if (s[i] === "}") return void i++;
      for (;;) {
        ws();
        if (s[i] !== '"') fail();
        str();
        ws();
        if (s[i] !== ":") fail();
        i++;
        value();
        ws();
        if (s[i] === ",") { i++; continue; }
        if (s[i] === "}") return void i++;
        fail();
      }
    } else if (ch === "[") {
      i++;
      ws();
      if (s[i] === "]") return void i++;
      for (;;) {
        value();
        ws();
        if (s[i] === ",") { i++; continue; }
        if (s[i] === "]") return void i++;
        fail();
      }
    } else if (ch === '"') str();
    else {
      const m = /^(-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?|true|false|null)/.exec(s.slice(i));
      if (!m) fail();
      i += (m as RegExpExecArray)[0].length;
    }
  };
  try {
    value();
    ws();
    if (i < s.length) fail();
    return null;
  } catch (e) {
    return typeof e === "number" ? e : null;
  }
}
const STATUSES: CheckStatus[] = ["pass", "fail", "warn", "skip"];

function parseVerify(raw: unknown): ApiVerify | null {
  if (!isObj(raw) || typeof raw.pass !== "boolean" || !Array.isArray(raw.checks)) return null;
  const checks: ApiCheck[] = [];
  for (const c of raw.checks) {
    if (!isObj(c)) continue;
    const status = STATUSES.includes(c.status as CheckStatus) ? (c.status as CheckStatus) : "skip";
    checks.push({
      id: str(c.id) ?? `check-${checks.length}`,
      label: str(c.label) ?? str(c.id) ?? "check",
      status,
      detail: typeof c.detail === "string" ? c.detail : "",
    });
  }
  return {
    pass: raw.pass,
    kind: str(raw.kind) ?? "unknown",
    verified_against: str(raw.verified_against),
    checks,
    summary: typeof raw.summary === "string" ? raw.summary : "",
  };
}

export async function postVerify(body: unknown, timeoutMs = 20_000): Promise<VerifyCall> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch("/api/gate/v1/verify", {
      method: "POST",
      cache: "no-store",
      signal: ctrl.signal,
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
    });
    let raw: unknown = null;
    try {
      raw = await res.json();
    } catch {
      /* non-JSON */
    }
    if (res.status === 429) return { ok: false, reason: "rate-limit", message: "Rate limited by the API. Wait a few seconds and press Verify again." };
    if (res.status === 413) return { ok: false, reason: "too-large", message: "The API rejected this input as too large (HTTP 413)." };
    if (res.status === 400) return { ok: false, reason: "bad-json", message: "The API could not read this input as JSON (HTTP 400)." };
    if (res.status >= 500 || res.status === 404 || res.status === 502 || res.status === 503) {
      return { ok: false, reason: "offline", message: `API unavailable (HTTP ${res.status}).` };
    }
    if (!res.ok) return { ok: false, reason: "error", message: `API error (HTTP ${res.status}).` };
    const data = parseVerify(raw);
    if (!data) return { ok: false, reason: "error", message: "The API answered in an unexpected format." };
    return { ok: true, data };
  } catch (e) {
    const aborted = e instanceof DOMException && e.name === "AbortError";
    return { ok: false, reason: "offline", message: aborted ? "API request timed out." : "API unreachable." };
  } finally {
    clearTimeout(timer);
  }
}

export type LoadResult = { ok: true; json: string; source: string } | { ok: false; message: string; empty?: boolean };

const asObj = (r: unknown) => (isObj(r) ? r : null);

async function loadJson(path: string): Promise<LoadResult> {
  const r = await apiGet<Record<string, unknown>>(path, asObj);
  if (!r.ok) {
    return { ok: false, message: r.offline ? "API offline." : r.status === 429 ? "Rate limited. Try again shortly." : `Could not load (${r.error}).` };
  }
  return { ok: true, json: JSON.stringify(r.data, null, 2), source: `GET ${path}` };
}

export const bundlePath = (evidenceId: string) => `/v1/decisions/${encodeURIComponent(evidenceId)}/bundle`;
export const loadBundle = (evidenceId: string) => loadJson(bundlePath(evidenceId));
export const loadRunEvidence = () => loadJson("/v1/evidence/run");

export async function recentDecisions(limit = 10): Promise<{ ok: true; items: Decision[] } | { ok: false; offline: boolean }> {
  const r = await fetchDecisions(limit);
  return r.ok ? { ok: true, items: r.data.items } : { ok: false, offline: r.offline };
}

export async function loadLatestBundle(): Promise<LoadResult> {
  const d = await recentDecisions(1);
  if (!d.ok) return { ok: false, message: "API offline." };
  if (d.items.length === 0) return { ok: false, message: "The ledger is empty.", empty: true };
  return loadBundle(d.items[0].evidence_id);
}

/** Fetch the real bundle for copy. Throws nothing; returns text or null. */
export async function fetchBundleText(evidenceId: string): Promise<string | null> {
  const r = await loadBundle(evidenceId);
  return r.ok ? r.json : null;
}

/** Demo-only edit: flip ONE field. Returns null when the JSON is not a decision bundle. */
export function tamper(raw: string): { text: string; note: string } | null {
  const p = parseInput(raw);
  if (!p.ok) return null;
  const b = p.value;
  if (typeof b.verdict !== "string" || typeof b.$schema !== "string") return null;
  const from = b.verdict.toUpperCase();
  const to = from === "RED" ? "GREEN" : from === "GREEN" ? "RED" : from === "YELLOW" ? "GREEN" : null;
  if (!to) return null;
  return { text: JSON.stringify({ ...b, verdict: to }, null, 2), note: `verdict changed ${from} \u2192 ${to}` };
}

export function isDecisionBundle(raw: string): boolean {
  const p = parseInput(raw);
  return p.ok && typeof p.value.verdict === "string" && typeof p.value.$schema === "string";
}
