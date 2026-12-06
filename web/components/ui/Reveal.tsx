"use client";

import type { CSSProperties, ElementType, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { useInView } from "@/lib/hooks";

/**
 * IntersectionObserver wrapper, fires once. `rule` draws a hairline left to right (500ms)
 * above the content; children rise 8px and fade in. `delay` in ms for staggering.
 */
export function Reveal({
  as,
  rule = false,
  rise = true,
  delay = 0,
  className,
  children,
}: {
  as?: ElementType;
  rule?: boolean;
  rise?: boolean;
  delay?: number;
  className?: string;
  children: ReactNode;
}) {
  const { ref, inView } = useInView<HTMLElement>();
  const Tag: ElementType = as ?? "div";
  return (
    <Tag
      ref={ref}
      style={{ "--d": `${delay}ms` } as CSSProperties}
      className={cn(rise && "reveal-rise", rule && "reveal-rule", inView && "reveal-in", className)}
    >
      {children}
    </Tag>
  );
}

/** Reveal state only, for components that stagger their own children. */
export { useInView };
