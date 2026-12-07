"use client";

import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { cn } from "@/lib/cn";
import { useInView, useReducedMotion } from "@/lib/hooks";
import { STATIONS, type Station, type StationState } from "@/lib/stations";

export type BatonTimelineProps = {
  /** "replay" loops on its own and is always captioned "illustrative replay"; "live" is driven by props. */
  mode: "replay" | "live";
  stations?: readonly Station[];
  /** live mode: index of the station currently holding the baton, -1 for none */
  activeIndex?: number;
  /** live mode: per-station state, same length as stations */
  states?: readonly StationState[];
  /** left-hand caption above the line (e.g. "4 SIE models on the live path") */
  caption?: ReactNode;
  /** hide the model id / call lines (compact progress line) */
  compact?: boolean;
  className?: string;
};

const STEP_MS = 900;
const CYCLE_TICKS = 11; // 6 stations x 900ms + hold, ~10s per loop
const ROW_PX = 88; // mobile row height; the baton is positioned from it

const NODE: Record<StationState, string> = {
  waiting: "border-line bg-bg",
  asking: "border-accent bg-accent-wash",
  passed: "border-accent bg-accent",
  failed: "border-red border-2 bg-bg",
  skipped: "border-dashed border-text-dim bg-transparent",
};

export function BatonTimeline({
  mode,
  stations = STATIONS,
  activeIndex = -1,
  states,
  caption,
  compact = false,
  className,
}: BatonTimelineProps) {
  const reduced = useReducedMotion();
  const { ref, inView } = useInView<HTMLDivElement>({ once: false, rootMargin: "0px", threshold: 0.05 });
  const [tick, setTick] = useState(0);
  const [cycle, setCycle] = useState(0);
  const n = stations.length;

  useEffect(() => {
    if (mode !== "replay" || reduced || !inView) return;
    const id = setInterval(() => {
      setTick((t) => {
        const next = (t + 1) % CYCLE_TICKS;
        if (next === 0) setCycle((c) => c + 1);
        return next;
      });
    }, STEP_MS);
    return () => clearInterval(id);
  }, [mode, reduced, inView]);

  const { active, st } = useMemo(() => {
    if (mode === "live") {
      const s = stations.map((_, i) => states?.[i] ?? "waiting");
      return { active: activeIndex, st: s as StationState[] };
    }
    if (reduced) return { active: n - 1, st: stations.map(() => "passed" as StationState) };
    if (tick >= n) return { active: tick === CYCLE_TICKS - 1 ? -1 : n - 1, st: stations.map(() => (tick === CYCLE_TICKS - 1 ? "waiting" : "passed") as StationState) };
    return {
      active: tick,
      st: stations.map((_, i) => (i < tick ? "passed" : i === tick ? "asking" : "waiting") as StationState),
    };
  }, [mode, stations, states, activeIndex, tick, reduced, n]);

  const vars = {
    "--bx": `${((Math.max(active, 0) + 0.5) / n) * 100}%`,
    "--by": `${Math.max(active, 0) * ROW_PX + 7.5}px`,
  } as CSSProperties;

  return (
    <div ref={ref} className={cn("w-full", className)}>
      {(caption || mode === "replay") && (
        <div className="t-mono-sm mb-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 text-text-muted">
          <span>{caption ?? ""}</span>
          {mode === "replay" && <span className="text-text-dim">illustrative replay</span>}
        </div>
      )}
      <div className="relative" style={vars} role="group" aria-label="Six stations a diff passes through">
        <ol className="relative m-0 grid list-none auto-rows-[88px] p-0 lg:auto-rows-auto lg:grid-cols-6">
          {/* the ruled line */}
          <li aria-hidden className="pointer-events-none absolute left-[7px] top-[7px] h-[440px] w-px bg-line lg:left-[8.3333%] lg:right-[8.3333%] lg:h-px lg:w-auto" />
          {stations.map((s, i) => {
            const state = st[i];
            return (
              <li key={s.id} className="relative flex gap-4 lg:flex-col lg:items-center lg:gap-3 lg:px-2 lg:text-center" data-state={state}>
                <span
                  aria-hidden
                  className={cn(
                    "relative z-[1] mt-0 block h-[15px] w-[15px] shrink-0 rounded-[2px] border transition-colors duration-200",
                    NODE[state],
                  )}
                />
                <div className="min-w-0">
                  <p className="t-mono-sm text-text-dim">{String(s.n).padStart(2, "0")}</p>
                  <p className="t-body font-bold text-text">{s.name}</p>
                  {!compact && (
                    <>
                      <p className="t-mono-sm mt-0.5 text-text-muted [overflow-wrap:anywhere]">{s.model ?? "no model"}</p>
                      <p className={cn("t-mono-sm", s.sie ? "text-accent" : "text-text-dim")}>{s.sie ? `SIE: ${s.call}` : "plain Python"}</p>
                    </>
                  )}
                  <span
                    className={cn("mt-1 block min-h-3", state === "asking" && s.sie ? "dots-ask" : "")}
                    role={state === "asking" && s.sie ? "img" : undefined}
                    aria-label={state === "asking" && s.sie ? "asking SIE" : undefined}
                  >
                    {state === "asking" && s.sie && (
                      <>
                        <i />
                        <i />
                        <i />
                      </>
                    )}
                    {state === "failed" && <span className="t-label text-red-ink">blocked here</span>}
                    {state === "skipped" && (
                      <span className="t-label inline-block border border-dashed border-line px-1.5 text-text-dim" title="An earlier station blocked, so this one did not run">
                        skipped
                      </span>
                    )}
                  </span>
                </div>
              </li>
            );
          })}
        </ol>

        {/* the baton: travels along the line, squashes on arrival */}
        {active >= 0 && (
          <span
            key={mode === "replay" ? cycle : "live"}
            aria-hidden
            className={cn(
              "pointer-events-none absolute z-10 block h-[11px] w-[11px] -translate-x-1/2 -translate-y-1/2",
              "left-[7.5px] top-[var(--by)] lg:left-[var(--bx)] lg:top-[7.5px]",
              !reduced && "transition-[left,top] duration-[700ms] ease-[cubic-bezier(.65,0,.35,1)]",
            )}
          >
            <span key={active} className={cn("relative block h-full w-full rounded-[1px] bg-accent", !reduced && "baton-squash")}>
              <span className="absolute bottom-full left-0 h-14 w-full bg-linear-to-t from-accent/35 to-transparent lg:bottom-0 lg:right-full lg:left-auto lg:h-full lg:w-20 lg:bg-linear-to-l" />
            </span>
          </span>
        )}
      </div>
      {mode === "live" && (
        <p className="sr-only" aria-live="polite">
          {active >= 0 && stations[active] ? `Station ${stations[active].n}: ${stations[active].name}` : "Waiting"}
        </p>
      )}
    </div>
  );
}
