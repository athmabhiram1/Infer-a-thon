/**
 * Page-local GET helper for the read-only /v1 endpoints. Same contract as lib/api.ts:
 * never throws, returns ApiResult. Kept here so the shared api.ts is not touched.
 */
import type { ApiResult } from "@/lib/api";

export type Obj = Record<string, unknown>;
export const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
export const str = (v: unknown): string | null => (typeof v === "string" && v.length > 0 ? v : null);
export const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
export const strArr = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

export async function apiGet<T>(path: string, parse: (raw: unknown) => T | null, timeoutMs = 12_000): Promise<ApiResult<T>> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`/api/gate${path}`, { cache: "no-store", signal: ctrl.signal, headers: { Accept: "application/json" } });
    let raw: unknown = null;
    let json = false;
    try {
      raw = await res.json();
      json = true;
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) {
      const detail = isObj(raw) && typeof raw.detail === "string" ? raw.detail : `HTTP ${res.status}`;
      return { ok: false, status: res.status, offline: !json && res.status >= 500, error: detail, body: json ? raw : null };
    }
    if (!json) return { ok: false, status: res.status, offline: false, error: "response was not JSON", body: null };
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