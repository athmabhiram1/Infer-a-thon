"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { buttonClasses, type ButtonVariant } from "./Button";
import { useToast } from "./Toast";

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch {
      return false;
    }
  }
}

/** Morphs to "Copied ✓" for 1.2s and fires a toast. `value` can be a thunk for lazy JSON bundles. */
export function CopyButton({
  value,
  label = "Copy",
  variant = "ghost",
  size = "sm",
  className,
  ariaLabel,
}: {
  value: string | (() => string);
  label?: string;
  variant?: ButtonVariant;
  size?: "sm" | "md";
  className?: string;
  ariaLabel?: string;
}) {
  const [done, setDone] = useState(false);
  const toast = useToast();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  return (
    <button
      type="button"
      aria-label={ariaLabel ?? label}
      onClick={async () => {
        const ok = await copyText(typeof value === "function" ? value() : value);
        if (!ok) { toast("Copy failed"); return; }
        setDone(true);
        toast("Copied \u2713");
        if (timer.current) clearTimeout(timer.current);
        timer.current = setTimeout(() => setDone(false), 1200);
      }}
      className={cn(buttonClasses({ variant, size, flat: true }), "min-w-[5.5rem]", done && "!text-accent", className)}
    >
      <span aria-live="polite">{done ? "Copied \u2713" : label}</span>
    </button>
  );
}
