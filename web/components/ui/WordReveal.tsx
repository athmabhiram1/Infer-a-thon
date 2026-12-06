import type { CSSProperties, ElementType } from "react";
import { cn } from "@/lib/cn";

/**
 * Mask-reveal per word (70ms stagger, 600ms). Pure CSS animation on first paint, so it is a
 * server component and needs no JS. Compose several for mixed styling; use `startIndex`
 * so the stagger continues across segments. Reduced motion shows final state (globals.css).
 */
export function WordReveal({
  text,
  as: Tag = "span",
  startIndex = 0,
  stagger = 70,
  className,
}: {
  text: string;
  as?: ElementType;
  startIndex?: number;
  stagger?: number;
  className?: string;
}) {
  const words = text.split(/\s+/).filter(Boolean);
  return (
    <Tag className={className} aria-label={text}>
      {words.map((w, i) => (
        <span key={`${w}-${i}`} aria-hidden className={cn("wr-word")}>
          <span className="wr-inner" style={{ "--d": `${(startIndex + i) * stagger}ms` } as CSSProperties}>
            {w}
          </span>
          {i < words.length - 1 ? "\u00A0" : ""}
        </span>
      ))}
    </Tag>
  );
}
