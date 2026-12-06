import { parsePrSource, type PrSource } from "@/lib/api";
import { asVerdict, type Verdict } from "@/lib/verdict";
import { apiGet, isObj, num, str, strArr, type Obj } from "./http";

/** One gate.verdict ledger row as served by GET /v1/decisions (field allowlist, no raw diff). */
export type Decision = {
  seq: number | null;
  ts: string | null;
  evidence_id: string;
  verdict: Verdict | null;
  why: string[];
  served_by: string | null;
  cost_usd: number | null;
  latency_ms: number | null;
  input_sha256: string | null;
  prev_hash: string | null;
  entry_hash: string | null;
  source: PrSource | null;
};
export type Neighbor = { evidence_id: string; seq: number | null; entry_hash: string | null };
export type DecisionDetail = Decision & { prev: Neighbor | null; next: Neighbor | null };
export type DecisionsPage = { items: Decision[]; next_before_seq: number | null; head_hash: string | null };
export type ChainVerify = { valid: boolean; entries: number | null; head_hash: string | null; broken_at_seq: number | null; reason: string | null };

export function parseDecision(r: unknown): Decision | null {
  if (!isObj(r)) return null;
  const evidence_id = str(r.evidence_id);
  if (!evidence_id) return null;
  return {
    seq: num(r.seq),
    ts: str(r.ts),
    evidence_id,
    verdict: asVerdict(r.verdict),
    why: strArr(r.why),
    served_by: str(r.served_by),
    cost_usd: num(r.cost_usd),
    latency_ms: num(r.latency_ms),
    input_sha256: str(r.input_sha256),
    prev_hash: str(r.prev_hash),
    entry_hash: str(r.entry_hash),
    source: parsePrSource(r.source),
  };
}

const parseNeighbor = (r: unknown): Neighbor | null =>
  isObj(r) && str(r.evidence_id) ? { evidence_id: str(r.evidence_id) as string, seq: num(r.seq), entry_hash: str(r.entry_hash) } : null;

export function parseDetail(r: unknown): DecisionDetail | null {
  const d = parseDecision(r);
  if (!d || !isObj(r)) return null;
  return { ...d, prev: parseNeighbor(r.prev), next: parseNeighbor(r.next) };
}

export const fetchDecisions = (limit = 25, beforeSeq: number | null = null) => {
  const q = new URLSearchParams({ limit: String(limit) });
  if (beforeSeq !== null) q.set("before_seq", String(beforeSeq));
  return apiGet<DecisionsPage>(`/v1/decisions?${q}`, (r) => {
    if (!isObj(r) || !Array.isArray(r.items)) return null;
    return {
      items: r.items.map(parseDecision).filter((d): d is Decision => d !== null),
      next_before_seq: num(r.next_before_seq),
      head_hash: str(r.head_hash),
    };
  });
};

export const fetchVerify = () =>
  apiGet<ChainVerify>("/v1/ledger/verify", (r) => {
    if (!isObj(r) || typeof r.valid !== "boolean") return null;
    return { valid: r.valid, entries: num(r.entries), head_hash: str(r.head_hash), broken_at_seq: num(r.broken_at_seq), reason: str(r.reason) };
  });

/** Receipt view of a ledger row (allowlisted fields, never a raw diff). NOT a verifiable bundle: use GET /v1/decisions/{id}/bundle. */
export function receiptOf(d: Decision | DecisionDetail): Obj {
  const out: Obj = {
    seq: d.seq,
    evidence_id: d.evidence_id,
    verdict: d.verdict,
    why: d.why,
    served_by: d.served_by,
    cost_usd: d.cost_usd,
    latency_ms: d.latency_ms,
    input_sha256: d.input_sha256,
    prev_hash: d.prev_hash,
    entry_hash: d.entry_hash,
  };
  if (d.ts) out.ts = d.ts;
  if (d.source) out.source = d.source;
  if ("prev" in d) {
    out.prev = d.prev;
    out.next = d.next;
  }
  return out;
}
