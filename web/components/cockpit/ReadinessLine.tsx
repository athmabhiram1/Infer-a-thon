"use client";

import { useEffect, useState } from "react";
import { healthLabel, useHealth } from "@/components/shell/HealthProvider";
import { Chip } from "@/components/ui/Chip";
import { StatusDot } from "@/components/ui/StatusDot";
import { EM_DASH } from "@/lib/verdict";

const DOT = { ready: "ready", up: "warming", offline: "offline", checking: "unknown" } as const;

/** Slim readiness line from /healthz. No box. */
export function ReadinessLine() {
  const h = useHealth();
  const [checked, setChecked] = useState<string>(EM_DASH);
  useEffect(() => {
    if (h.updatedAt) setChecked(new Date(h.updatedAt).toLocaleTimeString("en-GB"));
  }, [h.updatedAt]);
  const models = h.health?.prewarm_models ?? [];
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line pb-4" aria-label="API readiness">
      <span className="inline-flex items-center gap-2">
        <StatusDot state={DOT[h.phase]} pulse={h.phase === "ready"} />
        <span className="t-body font-bold text-text">{healthLabel(h).replace(" \u00B7 ", ", ")}</span>
      </span>
      {h.phase === "up" && <span className="t-mono-sm text-text-muted">POST /gate answers a RED fail-closed verdict until prewarm runs.</span>}
      {h.phase === "offline" && <span className="t-mono-sm text-text-muted">start it with: docker compose up -d --build api</span>}
      {models.length > 0 && (
        <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0" aria-label="Prewarmed models">
          {models.map((m) => (
            <li key={m}>
              <Chip mono tone="outline">
                {m}
              </Chip>
            </li>
          ))}
        </ul>
      )}
      <span className="t-mono-sm ml-auto text-text-dim">last checked {checked}</span>
    </div>
  );
}
