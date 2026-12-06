"use client";

import { useEffect, useMemo, useState } from "react";
import { BatonTimeline } from "@/components/baton/BatonTimeline";
import { indicativeStation, mapStages, STATION_COUNT } from "@/lib/cockpit/stages";
import { STATIONS, type StationState } from "@/lib/stations";
import type { Run } from "./useGateRun";

const WAITING: StationState[] = Array.from({ length: STATION_COUNT }, () => "waiting");

/** Indicative baton while a request is in flight: advances on a timer, snaps to the result on response. */
export function useIndicative(run: Run): { active: number; states: StationState[] } {
  const startedAt = run.phase === "running" ? run.startedAt : null;
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (startedAt === null) return;
    const tick = () => setNow(Date.now() - startedAt);
    tick();
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  }, [startedAt]);
  return useMemo(() => {
    if (startedAt === null) return { active: -1, states: WAITING };
    const a = indicativeStation(now);
    return { active: a, states: WAITING.map((_, i) => (i < a ? "passed" : i === a ? "asking" : "waiting")) as StationState[] };
  }, [startedAt, now]);
}

/** Six-station line under the columns. Shows the finished run, never an invented pass. */
export function ProgressLine({ run }: { run: Run }) {
  const done = run.phase === "done" ? run : null;
  const mapped = useMemo(() => (done ? mapStages(done.verdict.stages, done.verdict.verdict, done.verdict.why) : null), [done]);
  let caption: string;
  if (run.phase === "running") caption = "Running. The live baton is in the result panel; progress is indicative.";
  else if (done && mapped?.fromApi) caption = "Finished run. Stage results are reported by the API.";
  else if (done) caption = "Finished run. The API sent no per-stage detail, so passed stations are not shown; progress is indicative.";
  else caption = "Run the gate to see which stations a diff passed.";
  return (
    <section aria-labelledby="progress-h" className="border-t border-line pt-6">
      <h2 id="progress-h" className="t-label text-text-dim">
        Six stations
      </h2>
      <p className="t-mono-sm mb-5 mt-1 text-text-muted">{caption}</p>
      {run.phase !== "running" && (
        <BatonTimeline mode="live" compact stations={STATIONS} activeIndex={-1} states={mapped?.states ?? WAITING} />
      )}
    </section>
  );
}
