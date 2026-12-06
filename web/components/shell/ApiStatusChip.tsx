"use client";

import { cn } from "@/lib/cn";
import { StatusDot, type StatusState } from "@/components/ui/StatusDot";
import { healthLabel, useHealth } from "./HealthProvider";

/** Live API status from GET /healthz (polled in HealthProvider). `variant="dot"` hides the text visually. */
export function ApiStatusChip({ variant = "full", className }: { variant?: "full" | "dot" | "responsive"; className?: string }) {
  const h = useHealth();
  const state: StatusState = h.phase === "ready" ? "ready" : h.phase === "up" ? "warming" : h.phase === "offline" ? "offline" : "unknown";
  const full = healthLabel(h);
  const short = healthLabel(h, true);
  return (
    <span
      role="status"
      aria-label={full}
      title={full}
      className={cn("t-mono-sm inline-flex items-center gap-2 rounded-sm border border-line px-2.5 py-[7px] text-text-muted", className)}
    >
      <StatusDot state={state} pulse />
      {variant === "full" && <span>{full}</span>}
      {variant === "responsive" && (
        <>
          <span className="hidden xl:inline">{full}</span>
          <span className="hidden lg:inline xl:hidden">{short}</span>
          <span className="sr-only lg:hidden">{full}</span>
        </>
      )}
      {variant === "dot" && <span className="sr-only">{full}</span>}
    </span>
  );
}
