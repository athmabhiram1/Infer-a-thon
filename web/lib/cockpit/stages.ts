import type { GateStage } from "./client";
import type { StationState } from "@/lib/stations";

/** Station indexes: 0 veto, 1 PII extract, 2 safety guard, 3 leak scan, 4 route, 5 policy. */
export const STATION_COUNT = 6;

/** Backend stage name -> station indexes. `guard` covers PII extract and the safety guard. */
const STAGE_TO_STATIONS: Record<string, number[]> = {
  deterministic_veto: [0],
  guard: [1, 2],
  leak_scan: [3],
  route: [4],
  policy: [5],
};

/** Reason-code patterns that point at a station when a stage did not report the failure itself. */
const REASON_TO_STATION: Array<[RegExp, number]> = [
  [/secret|lockfile|veto|forbidden|protected|credential/i, 0],
  [/pii/i, 1],
  [/guard|unsafe|unparsed/i, 2],
  [/leak|embed/i, 3],
  [/route|rerank/i, 4],
  [/budget|ledger|evidence write|policy/i, 5],
];

export function stationForReason(why: readonly string[]): number | null {
  for (const w of why) for (const [re, i] of REASON_TO_STATION) if (re.test(w)) return i;
  return null;
}

export type StageMapping = {
  states: StationState[];
  /** true when per-stage data came from the API, false when it is only inferred */
  fromApi: boolean;
};

/**
 * Map the API `stages` onto the six stations. Without `stages` nothing is claimed as passed:
 * only a RED reason code that maps to a station marks that station failed.
 */
export function mapStages(stages: readonly GateStage[] | null | undefined, verdict: string, why: readonly string[]): StageMapping {
  const states: StationState[] = Array.from({ length: STATION_COUNT }, () => "waiting");
  const reasonStation = verdict === "RED" ? stationForReason(why) : null;
  if (stages && stages.length > 0) {
    for (const st of stages) {
      const idx = STAGE_TO_STATIONS[st.name];
      if (!idx) continue;
      if (st.status === "passed") for (const i of idx) states[i] = "passed";
      else if (st.status === "skipped") for (const i of idx) states[i] = "skipped";
      else if (st.status === "failed") {
        // one stage may feed two stations; blame the one the reason code names, else the last
        const blame = reasonStation !== null && idx.includes(reasonStation) ? reasonStation : idx[idx.length - 1];
        for (const i of idx) states[i] = i === blame ? "failed" : "passed";
      }
    }
    // a stage that never reported after a blocked one did not run: say so instead of leaving it empty
    const firstFailed = states.indexOf("failed");
    if (firstFailed >= 0) for (let i = firstFailed + 1; i < states.length; i++) if (states[i] === "waiting") states[i] = "skipped";
    return { states, fromApi: true };
  }
  if (reasonStation !== null) states[reasonStation] = "failed";
  return { states, fromApi: false };
}

/** Indicative timeline while a request is in flight: elapsed ms -> active station. */
const STEP_AT_MS = [0, 700, 2100, 3300, 4300, 4800];
export function indicativeStation(elapsedMs: number): number {
  let a = 0;
  for (let i = 0; i < STEP_AT_MS.length; i++) if (elapsedMs >= STEP_AT_MS[i]) a = i;
  return a;
}
