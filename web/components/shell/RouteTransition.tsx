"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

/** 180ms fade + 6px rise on every route change (disabled by reduced motion in globals.css). */
export function RouteTransition({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return (
    <div key={pathname} className="route-in">
      {children}
    </div>
  );
}
