"use client";

// Client component: FAIL_CLOSED_RULES lives in a "use client" module, so only a client module can read the array.
import { FAIL_CLOSED_RULES } from "@/components/overview/FailClosed";
import { Chip, VerdictChip } from "@/components/ui/Chip";

export function Matrix() {
  return (
    <ul className="m-0 list-none p-0">
      {FAIL_CLOSED_RULES.map((r) => (
        <li key={r.situation} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line py-4">
          <span className="t-body-lg text-text">{r.situation}</span>
          <span className="flex items-center gap-2">
            {r.verdict ? <VerdictChip verdict={r.verdict} /> : <Chip tone="accent">{r.word}</Chip>}
            {r.extra && <span className="t-mono-sm text-text-muted">{r.extra}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}
