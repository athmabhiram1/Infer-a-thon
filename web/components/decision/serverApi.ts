import { parseDetail, type DecisionDetail } from "@/components/ledger/ledgerApi";

/** Server-side only (reads BATONGATE_API_URL, same default as next.config.ts). Never exposed to the client. */
const API_URL = (process.env.BATONGATE_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export type DetailResult = { kind: "ok"; detail: DecisionDetail } | { kind: "notfound" } | { kind: "offline"; error: string } | { kind: "error"; error: string };

export async function loadDecision(id: string): Promise<DetailResult> {
  try {
    const res = await fetch(`${API_URL}/v1/decisions/${encodeURIComponent(id)}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
    if (res.status === 404) return { kind: "notfound" };
    if (!res.ok) return { kind: "error", error: `HTTP ${res.status}` };
    const detail = parseDetail(await res.json());
    return detail ? { kind: "ok", detail } : { kind: "error", error: "unexpected response shape" };
  } catch {
    return { kind: "offline", error: "API unreachable" };
  }
}

/** Neighbor details give the verdict and link hashes; a failure just leaves them unknown. */
export async function loadNeighbor(id: string | null): Promise<DecisionDetail | null> {
  if (!id) return null;
  const r = await loadDecision(id);
  return r.kind === "ok" ? r.detail : null;
}
