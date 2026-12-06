import { cn } from "@/lib/cn";

export type RingState = "idle" | "running" | "expired" | "consumed";

const R = 52;
const C = 2 * Math.PI * R;

const LABEL: Record<RingState, string> = {
  idle: "not issued",
  running: "seconds left",
  expired: "expired",
  consumed: "consumed",
};

/**
 * SVG countdown ring. `remainingMs` / `totalMs` come from the API's expires_in_seconds
 * (the receipt time plus that ttl is the expiry). Only the running state draws progress.
 */
export function ApprovalRing({ state, remainingMs, totalMs }: { state: RingState; remainingMs: number; totalMs: number }) {
  const frac = state === "running" && totalMs > 0 ? Math.max(0, Math.min(1, remainingMs / totalMs)) : 0;
  const secs = Math.ceil(Math.max(0, remainingMs) / 1000);
  return (
    <div
      role="timer"
      aria-label={state === "running" ? `Approval expires in ${secs} seconds` : `Approval ${LABEL[state]}`}
      data-state={state}
      className="relative h-[132px] w-[132px] shrink-0"
    >
      <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" aria-hidden>
        <circle cx="60" cy="60" r={R} fill="none" strokeWidth="6" className="stroke-line" />
        <circle
          cx="60"
          cy="60"
          r={R}
          fill="none"
          strokeWidth="6"
          strokeLinecap="butt"
          strokeDasharray={C}
          strokeDashoffset={C * (1 - frac)}
          className={cn(
            state === "running" && "stroke-accent",
            state === "consumed" && "stroke-text-dim",
            (state === "idle" || state === "expired") && "stroke-transparent",
          )}
        />
        {state === "consumed" && <circle cx="60" cy="60" r={R} fill="none" strokeWidth="6" className="stroke-text-dim" />}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        {state === "running" ? (
          <>
            <span className="font-display text-[34px] font-bold leading-none tabular-nums text-text">{secs}</span>
            <span className="t-mono-sm mt-1 text-text-muted">{LABEL.running}</span>
          </>
        ) : (
          <span className="t-label px-3 text-text-muted">{LABEL[state]}</span>
        )}
      </div>
    </div>
  );
}
