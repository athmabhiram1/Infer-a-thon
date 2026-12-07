"use client";

import { useEffect, useState } from "react";
import { cn } from "@/lib/cn";

export const THEME_KEY = "batongate-theme";
type Theme = "light" | "night";

export function ThemeToggle({ className }: { className?: string }) {
  const [theme, setTheme] = useState<Theme | null>(null);
  useEffect(() => {
    let night = document.documentElement.getAttribute("data-theme") === "night";
    // The head bootstrap script does not run when Next serves its error shell (e.g. notFound() in
    // /decision/[id]); re-apply the stored theme here so those pages are not forced to light.
    if (!night) {
      try {
        if (localStorage.getItem(THEME_KEY) === "night") {
          document.documentElement.setAttribute("data-theme", "night");
          night = true;
        }
      } catch {
        /* storage unavailable: keep light */
      }
    }
    setTheme(night ? "night" : "light");
  }, []);
  const toggle = () => {
    const next: Theme = theme === "night" ? "light" : "night";
    if (next === "night") document.documentElement.setAttribute("data-theme", "night");
    else document.documentElement.removeAttribute("data-theme");
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      /* storage unavailable: theme still applies for this session */
    }
    setTheme(next);
  };
  const night = theme === "night";
  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={night}
      aria-label={night ? "Switch to light theme" : "Switch to Night Press theme"}
      title={night ? "Light" : "Night Press"}
      className={cn(
        "inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line text-text-muted transition-colors duration-150 hover:border-accent hover:text-accent",
        className,
      )}
    >
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
        {night ? (
          <>
            <circle cx="8" cy="8" r="3" />
            <path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4" />
          </>
        ) : (
          <path d="M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7z" />
        )}
      </svg>
    </button>
  );
}
