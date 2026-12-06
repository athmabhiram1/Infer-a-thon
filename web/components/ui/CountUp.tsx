"use client";

import { useEffect, useRef, useState } from "react";
import { EM_DASH } from "@/lib/verdict";
import { useReducedMotion } from "@/lib/hooks";

/**
 * Counts 0 -> value over 600ms, once, the first time a numeric value arrives.
 * null/undefined renders an em dash. Later value changes snap (no re-animation).
 */
export function CountUp({
  value,
  duration = 600,
  decimals = 0,
  suffix = "",
  prefix = "",
  className,
}: {
  value: number | null | undefined;
  duration?: number;
  decimals?: number;
  suffix?: string;
  prefix?: string;
  className?: string;
}) {
  const reduced = useReducedMotion();
  const animated = useRef(false);
  const [shown, setShown] = useState<number | null>(null);
  const known = typeof value === "number" && Number.isFinite(value);

  useEffect(() => {
    if (!known) {
      setShown(null);
      return;
    }
    if (animated.current || reduced) {
      animated.current = true;
      setShown(value);
      return;
    }
    animated.current = true;
    let raf = 0;
    const t0 = performance.now();
    const step = (t: number) => {
      const p = Math.min(1, (t - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setShown((value as number) * eased);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value, known, reduced, duration]);

  if (!known) return <span className={className}>{EM_DASH}</span>;
  const n = shown ?? (reduced ? (value as number) : 0);
  return (
    <span className={className} style={{ fontVariantNumeric: "tabular-nums" }}>
      {prefix}
      {n.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}
      {suffix}
    </span>
  );
}
