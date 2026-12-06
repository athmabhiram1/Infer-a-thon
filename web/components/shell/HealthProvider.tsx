"use client";

import { createContext, useContext, useMemo, type ReactNode } from "react";
import { getHealth, type ApiResult, type Health } from "@/lib/api";
import { usePolling } from "@/lib/hooks";

export type HealthState = {
  /** null until the first poll completes */
  result: ApiResult<Health> | null;
  /** "checking" before the first poll, then up/offline; ready means prewarm receipt is valid */
  phase: "checking" | "offline" | "up" | "ready";
  health: Health | null;
  /** epoch ms of last completed poll */
  updatedAt: number | null;
  refresh: () => void;
};

const Ctx = createContext<HealthState>({ result: null, phase: "checking", health: null, updatedAt: null, refresh: () => {} });

/** Live `/healthz` state shared by the whole app. Polls every 5s, paused while the tab is hidden. */
export const useHealth = () => useContext(Ctx);

export function healthLabel(s: HealthState, short = false): string {
  switch (s.phase) {
    case "checking":
      return "Checking API\u2026";
    case "offline":
      return "API offline";
    case "up":
      return short ? "API up, not warmed" : "API up, models not warmed";
    case "ready":
      return short || s.health?.warm_ms == null ? "API ready" : `API ready \u00B7 warmed in ${Math.round(s.health.warm_ms).toLocaleString("en-US")} ms`;
  }
}

export function HealthProvider({ children }: { children: ReactNode }) {
  const { data, updatedAt, refresh } = usePolling(getHealth, 5000, { pauseWhenHidden: true });
  const value = useMemo<HealthState>(() => {
    const health = data?.ok ? data.data : null;
    const phase: HealthState["phase"] = !data ? "checking" : !data.ok ? "offline" : data.data.loaded ? "ready" : "up";
    return { result: data, phase, health, updatedAt, refresh };
  }, [data, updatedAt, refresh]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
