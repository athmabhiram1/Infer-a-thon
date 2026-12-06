import { asVerdict, type Verdict } from "@/lib/verdict";
import { apiGet, isObj, num, str, strArr } from "@/components/ledger/http";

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

export type EvalReport = {
  mode: string | null;
  generated_utc: string | null;
  verdict_match: number | null;
  n: number | null;
  p50_ms: number | null;
  p95_ms: number | null;
  cost: { metered_rows: number | null; unknown_rows: number | null; total_known: number | null };
  /** confusion[expected][actual] = count */
  confusion: Record<string, Record<string, number>>;
  rows: EvalRow[];
  rows_truncated: boolean;
};

export const fetchEvalReport = () =>
  apiGet<EvalReport>(
    "/v1/evals/latest",
    (r) => {
      if (!isObj(r)) return null;
      const lat = isObj(r.latency_ms) ? r.latency_ms : {};
      const cost = isObj(r.cost_usd) ? r.cost_usd : {};
      const confusion: EvalReport["confusion"] = {};
      if (isObj(r.confusion_expected_by_actual)) {
        for (const [exp, row] of Object.entries(r.confusion_expected_by_actual)) {
          if (!isObj(row)) continue;
          confusion[exp] = {};
          for (const [act, n] of Object.entries(row)) if (typeof n === "number") confusion[exp][act] = n;
        }
      }
      const rows = (Array.isArray(r.rows) ? r.rows.filter(isObj) : []).map((e) => ({
        id: str(e.id) ?? "",
        set: str(e.set),
        expected: asVerdict(e.expected),
        actual: asVerdict(e.actual),
        match: e.match === true,
        latency_ms: num(e.latency_ms),
        cost_usd: num(e.cost_usd),
        why: strArr(e.why),
      }));
      return {
        mode: str(r.mode),
        generated_utc: str(r.generated_utc),
        verdict_match: num(r.verdict_match),
        n: num(r.n),
        p50_ms: num(lat.p50),
        p95_ms: num(lat.p95),
        cost: { metered_rows: num(cost.metered_rows), unknown_rows: num(cost.unknown_rows), total_known: num(cost.total_known) },
        confusion,
        rows,
        rows_truncated: r.rows_truncated === true,
      };
    },
    20_000,
  );
