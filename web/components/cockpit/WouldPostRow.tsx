"use client";
import { useId, useState } from "react";
import { Chip } from "@/components/ui/Chip";
import { cn } from "@/lib/cn";
/** Dry-run PR comment, collapsed by default. Renders nothing when the API sent no would_post. */
export function WouldPostRow({ markdown }: { markdown: string | null | undefined }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!markdown) return null;
  return (
    <div className="border-t border-line pt-4">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-3 rounded-sm text-left"
      >
        <span className="flex flex-wrap items-center gap-3">
          <span className="t-label text-text-dim">Would post (dry run)</span>
          <Chip tone="outline" mono>not posted</Chip>
        </span>
        <svg
          aria-hidden
          width="14"
          height="14"
          viewBox="0 0 14 14"
          className={cn("shrink-0 text-text-muted transition-transform duration-150", open && "rotate-180")}
        >
          <path d="M2 4.5 7 9.5 12 4.5" fill="none" stroke="currentColor" strokeWidth="2" />
        </svg>
      </button>
      <div id={id} hidden={!open} className="mt-3">
        <pre className="t-mono-sm m-0 overflow-x-auto whitespace-pre-wrap border border-line bg-bg p-3 [overflow-wrap:anywhere]">{markdown}</pre>
      </div>
    </div>
  );
}
