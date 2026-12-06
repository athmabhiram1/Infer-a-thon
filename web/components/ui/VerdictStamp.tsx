import type { CSSProperties } from "react";
import { cn } from "@/lib/cn";
import { EM_DASH, VERDICT_FILL, VERDICT_GLYPH, type Verdict } from "@/lib/verdict";

export type StampSize = "sm" | "md" | "xl";

const BOX: Record<StampSize, string> = {
  sm: "h-14 w-14 gap-0.5 border-2",
  md: "h-28 w-28 gap-1 border-[3px]",
  xl: "h-[208px] w-[208px] gap-2 border-4",
};
const GLYPH: Record<StampSize, string> = { sm: "text-[16px]", md: "text-[30px]", xl: "text-[64px]" };
const WORD: Record<StampSize, string> = {
  sm: "text-[10px] tracking-[0.08em]",
  md: "text-[15px] tracking-[0.12em]",
  xl: "text-[30px] tracking-[0.14em]",
};
const GLYPH_BOX: Record<StampSize, string> = { sm: "h-[18px]", md: "h-[34px]", xl: "h-[72px]" };
const DEFAULT_ROTATE: Record<StampSize, number> = { sm: 0, md: -3, xl: -6 };

/**
 * Square ink stamp. verdict null/undefined renders a neutral dash (never an invented verdict).
 * `animate` plays the landing (scale 1.25 + 4deg -> 1, 220ms, plus one ring). Re-key the
 * component on verdict change to replay it. `shadow` is the single allowed hard shadow.
 * `label` is a caption inside the stamp (e.g. "FAIL-CLOSED").
 */
export function VerdictStamp({
  verdict,
  size = "md",
  rotate,
  animate = true,
  shadow = false,
  label,
  className,
}: {
  verdict: Verdict | null | undefined;
  size?: StampSize;
  rotate?: number;
  animate?: boolean;
  shadow?: boolean;
  label?: string;
  className?: string;
}) {
  const rot = rotate ?? DEFAULT_ROTATE[size];
  const style = { "--rot": `${rot}deg` } as CSSProperties;
  const known = verdict === "GREEN" || verdict === "YELLOW" || verdict === "RED";
  return (
    <div
      role="img"
      aria-label={known ? `Verdict ${verdict}` : "Verdict unknown"}
      style={style}
      className={cn(
        "stamp relative inline-flex shrink-0 flex-col items-center justify-center rounded-sm border-current font-bold uppercase",
        BOX[size],
        known ? VERDICT_FILL[verdict] : "border-line bg-transparent text-text-dim",
        known && animate && "stamp-animate",
        shadow && "shadow-hard",
        className,
      )}
    >
      {known && animate && <span aria-hidden className="stamp-ring" />}
      <span aria-hidden className={cn("flex items-center justify-center overflow-hidden leading-none", GLYPH[size], GLYPH_BOX[size])}>
        {known ? VERDICT_GLYPH[verdict] : EM_DASH}
      </span>
      <span className={cn("leading-none", WORD[size])}>{known ? verdict : "unknown"}</span>
      {label && size !== "sm" && (
        <span className={cn("leading-none opacity-90", size === "xl" ? "mt-1 text-[12px] tracking-[0.18em]" : "text-[10px] tracking-[0.14em]")}>
          {label}
        </span>
      )}
    </div>
  );
}
