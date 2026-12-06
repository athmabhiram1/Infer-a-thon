import { cn } from "@/lib/cn";

export type StatusState = "ready" | "warming" | "offline" | "unknown";

/** Small square-ish status mark. Not a verdict colour: accent = ready, hollow = not. */
export function StatusDot({ state, pulse = false, className }: { state: StatusState; pulse?: boolean; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block h-2 w-2 shrink-0 rounded-full border",
        state === "ready" && "border-accent bg-accent",
        state === "warming" && "border-accent bg-accent-wash",
        state === "offline" && "border-text-dim bg-transparent",
        state === "unknown" && "border-line bg-surface-2",
        pulse && state === "ready" && "status-pulse",
        className,
      )}
    />
  );
}
