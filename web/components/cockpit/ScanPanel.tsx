"use client";

import { useMemo, useRef } from "react";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";

const MAX_NUMBERED = 5000;
const LIMIT_BYTES = 128 * 1024;

export type ScanPanelProps = {
  diff: string;
  onDiff: (v: string) => void;
  budget: string;
  onBudget: (v: string) => void;
  onRun: () => void;
  onSample: () => void;
  onClear: () => void;
  running: boolean;
  /** API unreachable: Run is disabled */
  offline: boolean;
  sampleLoaded: boolean;
  diffError: string | null;
  budgetError: string | null;
};

export function ScanPanel(p: ScanPanelProps) {
  const gutter = useRef<HTMLDivElement>(null);
  const lineCount = useMemo(() => (p.diff.length === 0 ? 1 : p.diff.split("\n").length), [p.diff]);
  const numbers = useMemo(() => {
    const n = Math.min(lineCount, MAX_NUMBERED);
    return Array.from({ length: n }, (_, i) => i + 1).join("\n");
  }, [lineCount]);
  const bytes = useMemo(() => new Blob([p.diff]).size, [p.diff]);
  const over = bytes > LIMIT_BYTES;
  return (
    <section aria-labelledby="scan-h" className="flex min-w-0 flex-col border border-line">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 id="scan-h" className="t-label text-text-dim">
          Scan
        </h2>
        <Button size="sm" variant="secondary" onClick={p.onSample} disabled={p.running}>
          Load sample
        </Button>
      </div>
      <form
        className="flex flex-1 flex-col gap-4 p-4"
        onSubmit={(e) => {
          e.preventDefault();
          p.onRun();
        }}
        noValidate
      >
        <div>
          <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-2">
            <label htmlFor="diff-input" className="t-body font-bold">
              Unified diff
            </label>
            {p.sampleLoaded ? (
              <span className="t-mono-sm text-accent">Synthetic sample, not a real pull request</span>
            ) : (
              <span className="t-mono-sm text-text-dim">paste a unified diff</span>
            )}
          </div>
          <div
            className={cn(
              "flex h-[340px] overflow-hidden rounded-sm border bg-bg focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent",
              p.diffError ? "border-red" : "border-line",
            )}
          >
            <div
              ref={gutter}
              aria-hidden
              className="t-mono-sm w-12 shrink-0 select-none overflow-hidden whitespace-pre border-r border-line bg-surface py-3 pr-2 text-right text-text-dim"
              style={{ lineHeight: "20px" }}
            >
              {numbers}
            </div>
            <textarea
              id="diff-input"
              value={p.diff}
              onChange={(e) => p.onDiff(e.target.value)}
              onScroll={(e) => {
                if (gutter.current) gutter.current.scrollTop = e.currentTarget.scrollTop;
              }}
              wrap="off"
              spellCheck={false}
              autoCapitalize="off"
              autoCorrect="off"
              aria-invalid={p.diffError ? true : undefined}
              aria-describedby={p.diffError ? "diff-error" : "diff-meta"}
              placeholder={"diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,3 +1,4 @@"}
              className="t-mono min-w-0 flex-1 resize-none overflow-auto whitespace-pre bg-transparent px-3 py-3 text-text outline-none placeholder:text-text-dim"
              style={{ lineHeight: "20px" }}
            />
          </div>
          <p id="diff-meta" className="t-mono-sm mt-1.5 flex flex-wrap justify-between gap-2 text-text-dim">
            <span>
              {p.diff.length === 0 ? "empty" : `${lineCount.toLocaleString("en-US")} lines, ${(bytes / 1024).toFixed(1)} KiB`}
            </span>
            {over && <span className="text-text">Over 128 KiB: the API blocks it as RED.</span>}
            {p.diff.length > 0 && (
              <button type="button" onClick={p.onClear} className="underline underline-offset-4 hover:text-text">
                Clear
              </button>
            )}
          </p>
          {p.diffError && (
            <p id="diff-error" className="t-body mt-1 font-bold text-red">
              {p.diffError}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="budget-input" className="t-body mb-1.5 block font-bold">
              Budget (cents)
            </label>
            <input
              id="budget-input"
              value={p.budget}
              onChange={(e) => p.onBudget(e.target.value)}
              inputMode="numeric"
              autoComplete="off"
              aria-invalid={p.budgetError ? true : undefined}
              aria-describedby={p.budgetError ? "budget-error" : undefined}
              className={cn(
                "t-mono h-11 w-28 rounded-sm border bg-bg px-3 text-text outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
                p.budgetError ? "border-red" : "border-line",
              )}
            />
          </div>
          <Button type="submit" disabled={p.running || p.offline} aria-disabled={p.running || p.offline}>
            {p.running ? "Running\u2026" : "Run gate"}
          </Button>
        </div>
        {p.budgetError && (
          <p id="budget-error" className="t-body -mt-2 font-bold text-red">
            {p.budgetError}
          </p>
        )}
        {p.offline && <p className="t-mono-sm -mt-2 text-text-muted">Run is disabled while the API is unreachable.</p>}
      </form>
    </section>
  );
}
