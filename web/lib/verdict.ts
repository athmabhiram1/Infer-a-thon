export type Verdict = "GREEN" | "YELLOW" | "RED";

export const VERDICTS: readonly Verdict[] = ["GREEN", "YELLOW", "RED"] as const;

export const VERDICT_GLYPH: Record<Verdict, string> = {
  GREEN: "\u25CF", // circle
  YELLOW: "\u25B2", // triangle
  RED: "\u25A0", // square
};

/** Tailwind classes. Verdict colours are used only on verdicts. */
export const VERDICT_FILL: Record<Verdict, string> = {
  GREEN: "bg-green text-on-green",
  YELLOW: "bg-yellow text-on-yellow",
  RED: "bg-red text-on-red",
};
export const VERDICT_TEXT: Record<Verdict, string> = {
  GREEN: "text-green-ink",
  YELLOW: "text-yellow-ink",
  RED: "text-red-ink",
};
export const VERDICT_VAR: Record<Verdict, string> = {
  GREEN: "var(--green)",
  YELLOW: "var(--yellow)",
  RED: "var(--red)",
};

export function asVerdict(v: unknown): Verdict | null {
  if (typeof v !== "string") return null;
  const u = v.toUpperCase();
  return u === "GREEN" || u === "YELLOW" || u === "RED" ? u : null;
}

export const EM_DASH = "\u2014";
