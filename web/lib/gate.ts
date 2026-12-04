export type GateRow = {
  id: string;
  verdict: string;
  why: string[];
  served_by: string | null;
  cost: number | null;
  metering: unknown;
  latency: number;
};

export type RecentResponse = {
  requests: GateRow[];
};

export const GATE_BASE_URL =
  process.env.NEXT_PUBLIC_GATE_BASE_URL ??
  process.env.SIE_BASE_URL ??
  "http://localhost:8000";

/** Honest stub: shapes only, NO verdicts. Verdict column stays "— (offline)". */
export const STUB_ROWS: GateRow[] = [
  { id: "ev_stub_01", verdict: "", why: ["stub: backend unreachable"], served_by: null, cost: null, metering: null, latency: 0 },
  { id: "ev_stub_02", verdict: "", why: ["stub: backend unreachable"], served_by: null, cost: null, metering: null, latency: 0 },
  { id: "ev_stub_03", verdict: "", why: ["stub: backend unreachable"], served_by: null, cost: null, metering: null, latency: 0 },
];

export async function fetchRecent(base: string = GATE_BASE_URL): Promise<{ rows: GateRow[]; live: boolean }> {
  try {
    const res = await fetch(`${base.replace(/\/$/, "")}/v1/_debug/recent`, { cache: "no-store" });
    if (!res.ok) return { rows: STUB_ROWS, live: false };
    const data = (await res.json()) as RecentResponse;
    if (!data || !Array.isArray(data.requests)) return { rows: STUB_ROWS, live: false };
    return { rows: data.requests as GateRow[], live: true };
  } catch {
    return { rows: STUB_ROWS, live: false };
  }
}

export function p95(latencies: number[]): number | null {
  if (latencies.length === 0) return null;
  const sorted = [...latencies].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.ceil(0.95 * sorted.length) - 1);
  return sorted[idx];
}

/** Baseline for the cost strip ($/verdict). Conservative placeholder; wired to real data when live. */
export const COST_BASELINE_USD = 0.02;

export function totalCost(rows: GateRow[]): number | null {
  const costs = rows.map((r) => r.cost).filter((c): c is number => typeof c === "number");
  if (costs.length === 0) return null;
  return costs.reduce((a, b) => a + b, 0);
}
