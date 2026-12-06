import type { CSSProperties, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { VERDICT_FILL, VERDICT_GLYPH, type Verdict } from "@/lib/verdict";

export type ChipTone = "neutral" | "accent" | "outline" | Verdict;

const TONE: Record<ChipTone, string> = {
  neutral: "border-line bg-surface text-text-muted",
  accent: "border-accent bg-accent-wash text-accent",
  outline: "border-line bg-transparent text-text-muted",
  GREEN: `border-transparent ${VERDICT_FILL.GREEN}`,
  YELLOW: `border-transparent ${VERDICT_FILL.YELLOW}`,
  RED: `border-transparent ${VERDICT_FILL.RED}`,
};

export function Chip({
  tone = "neutral",
  mono = false,
  className,
  style,
  children,
  title,
}: {
  tone?: ChipTone;
  mono?: boolean;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
  title?: string;
}) {
  return (
    <span
      title={title}
      style={style}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-2 py-[3px] align-middle transition-[background-color,color,border-color] duration-300",
        mono ? "t-mono-sm" : "t-label !tracking-[0.1em]",
        TONE[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** glyph + word, colour only because it is a verdict */
export function VerdictChip({ verdict, className, style }: { verdict: Verdict | null | undefined; className?: string; style?: CSSProperties }) {
  if (!verdict) return <Chip tone="outline" className={className} style={style}>{"\u2014"} unknown</Chip>;
  return (
    <Chip tone={verdict} className={className} style={style}>
      <span aria-hidden>{VERDICT_GLYPH[verdict]}</span>
      {verdict}
    </Chip>
  );
}
