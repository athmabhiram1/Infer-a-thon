"use client";

import { useEffect, useMemo, useRef } from "react";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { QUICK_PRS } from "@/lib/cockpit/github";
import { GhErrorView } from "./GhErrorView";
import { DiffPreview, PrCard, PrCardSkeleton } from "./PrCard";
import type { PrState } from "./usePrFetch";

const MAX_NUMBERED = 5000;
const LIMIT_BYTES = 128 * 1024;

export type ScanMode = "pr" | "diff";

export type ScanPanelProps = {
  mode: ScanMode;
  onMode: (m: ScanMode) => void;
  // paste-diff mode
  diff: string;
  onDiff: (v: string) => void;
  onSample: () => void;
  onClear: () => void;
  sampleLoaded: boolean;
  diffError: string | null;
  /** bumps whenever the diff is replaced from outside (sample), so the editor reopens at the top */
  topKey: number;
  // PR link mode
  url: string;
  onUrl: (v: string) => void;
  onUrlBlur: () => void;
  urlHint: string | null;
  pr: PrState;
  knownLimit: number | null;
  onFetch: () => void;
  onPickPr: (url: string) => void;
  // shared
  budget: string;
  onBudget: (v: string) => void;
  onRun: () => void;
  running: boolean;
  /** API unreachable: Run is disabled */
  offline: boolean;
  budgetError: string | null;
};

function ModeSwitch({ mode, onMode, disabled }: { mode: ScanMode; onMode: (m: ScanMode) => void; disabled: boolean }) {
  const opts: Array<[ScanMode, string]> = [
    ["pr", "GitHub PR link"],
    ["diff", "Paste diff"],
  ];
  return (
    <div role="radiogroup" aria-label="Diff source" className="flex gap-1">
      {opts.map(([m, label]) => (
        <button
          key={m}
          type="button"
          role="radio"
          aria-checked={mode === m}
          disabled={disabled}
          onClick={() => onMode(m)}
          className={cn(
            "t-label h-9 rounded-sm border px-3 transition-colors disabled:opacity-50",
            mode === m ? "border-accent bg-accent-wash text-accent" : "border-transparent text-text-muted hover:text-text",
          )}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export function ScanPanel(p: ScanPanelProps) {
  const prOk = p.pr.phase === "ok" ? p.pr.data : null;
  const fetching = p.pr.phase === "loading";
  const runDisabled = p.running || p.offline || (p.mode === "pr" && !prOk);
  return (
    <section aria-labelledby="scan-h" className="flex min-w-0 flex-col border border-line">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2">
        <h2 id="scan-h" className="t-label text-text-dim">
          Scan
        </h2>
        <ModeSwitch mode={p.mode} onMode={p.onMode} disabled={p.running} />
      </div>
      <div className="flex flex-1 flex-col gap-4 p-4">
        {p.mode === "pr" ? (
          <>
            <form
              noValidate
              onSubmit={(e) => {
                e.preventDefault();
                p.onFetch();
              }}
            >
              <label htmlFor="pr-input" className="t-body mb-1.5 block font-bold">
                Public GitHub pull request
              </label>
              <div className="flex flex-wrap gap-2">
                <input
                  id="pr-input"
                  type="url"
                  value={p.url}
                  onChange={(e) => p.onUrl(e.target.value)}
                  onBlur={p.onUrlBlur}
                  placeholder="https://github.com/owner/repo/pull/123"
                  autoComplete="off"
                  spellCheck={false}
                  autoCapitalize="off"
                  aria-invalid={p.urlHint ? true : undefined}
                  aria-describedby={p.urlHint ? "pr-hint" : "pr-help"}
                  className={cn(
                    "t-mono h-11 min-w-0 flex-1 basis-[16rem] rounded-sm border bg-bg px-3 text-text outline-none placeholder:text-text-dim focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
                    p.urlHint ? "border-red" : "border-line",
                  )}
                />
                <Button type="submit" disabled={fetching || p.running || p.offline} aria-disabled={fetching || p.running || p.offline}>
                  {fetching ? "Fetching\u2026" : "Fetch PR"}
                </Button>
              </div>
              {p.urlHint ? (
                <p id="pr-hint" className="t-body mt-1.5 font-bold text-red-ink">
                  {p.urlHint}
                </p>
              ) : (
                <p id="pr-help" className="t-mono-sm mt-1.5 text-text-dim">
                  github.com pull requests only. The diff is fetched by the API, then gated.
                </p>
              )}
              <div className="mt-3">
                <p className="t-label text-text-dim">Real PRs to try</p>
                <ul className="m-0 mt-1.5 flex list-none flex-wrap gap-x-4 gap-y-1 p-0">
                  {QUICK_PRS.map((q) => (
                    <li key={q.url} className="t-mono-sm">
                      <a
                        href={`/cockpit?pr=${encodeURIComponent(q.url)}`}
                        onClick={(e) => {
                          e.preventDefault();
                          p.onPickPr(q.url);
                        }}
                        className="text-accent underline underline-offset-4"
                      >
                        {q.label}
                      </a>
                      <span className="text-text-dim"> {q.note}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </form>
            <p className="sr-only" aria-live="polite">
              {fetching
                ? "Fetching the pull request from GitHub"
                : prOk
                  ? `Fetched ${prOk.source.owner}/${prOk.source.repo} pull request ${prOk.source.number}, diff ${(prOk.diff_bytes / 1024).toFixed(1)} KiB`
                  : p.pr.phase === "error"
                    ? `Could not fetch the pull request: ${p.pr.error.code}`
                    : ""}
            </p>
            {fetching && <PrCardSkeleton />}
            {p.pr.phase === "error" && <GhErrorView error={p.pr.error} knownLimit={p.knownLimit} />}
            {prOk && (
              <div className="flex min-h-0 flex-1 flex-col border border-line">
                <PrCard data={prOk} onRefetch={p.onFetch} busy={fetching || p.running} />
                <DiffPreview diff={prOk.diff} />
              </div>
            )}
          </>
        ) : (
          <DiffEditor {...p} />
        )}
        <form
          className="flex flex-wrap items-end gap-4"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            p.onRun();
          }}
        >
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
          <Button type="submit" disabled={runDisabled} aria-disabled={runDisabled}>
            {p.running ? "Running\u2026" : "Run gate"}
          </Button>
          {p.mode === "pr" && !prOk && !fetching && <span className="t-mono-sm pb-3 text-text-dim">Fetch a pull request first.</span>}
          {p.mode === "pr" && prOk && !p.running && <span className="t-mono-sm pb-3 text-text-dim">Sends the link, not the diff. The API re-fetches and verifies it.</span>}
        </form>
        {p.budgetError && (
          <p id="budget-error" className="t-body -mt-2 font-bold text-red-ink">
            {p.budgetError}
          </p>
        )}
        {p.offline && <p className="t-mono-sm -mt-2 text-text-muted">Run is disabled while the API is unreachable.</p>}
      </div>
    </section>
  );
}

function DiffEditor(p: ScanPanelProps) {
  const gutter = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const lineCount = useMemo(() => (p.diff.length === 0 ? 1 : p.diff.split("\n").length), [p.diff]);
  const numbers = useMemo(() => {
    const n = Math.min(lineCount, MAX_NUMBERED);
    return Array.from({ length: n }, (_, i) => i + 1).join("\n");
  }, [lineCount]);
  const bytes = useMemo(() => new Blob([p.diff]).size, [p.diff]);
  const over = bytes > LIMIT_BYTES;

  // open at the top whenever the diff is loaded from outside (mount, sample)
  useEffect(() => {
    const a = area.current;
    if (!a) return;
    a.scrollTop = 0;
    a.scrollLeft = 0;
    a.setSelectionRange(0, 0);
    if (gutter.current) gutter.current.scrollTop = 0;
  }, [p.topKey]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-2">
        <label htmlFor="diff-input" className="t-body font-bold">
          Unified diff
        </label>
        <span className="flex flex-wrap items-baseline gap-3">
          {p.sampleLoaded ? (
            <span className="t-mono-sm text-accent">Synthetic sample, not a real pull request</span>
          ) : (
            <span className="t-mono-sm text-text-dim">paste a unified diff</span>
          )}
          <Button size="sm" variant="secondary" onClick={p.onSample} disabled={p.running}>
            Load sample
          </Button>
        </span>
      </div>
      <div
        className={cn(
          "flex min-h-[340px] flex-1 overflow-hidden rounded-sm border bg-bg focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent",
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
          ref={area}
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
        <span>{p.diff.length === 0 ? "empty" : `${lineCount.toLocaleString("en-US")} lines, ${(bytes / 1024).toFixed(1)} KiB`}</span>
        {over && <span className="text-text">Over 128 KiB: the API blocks it as RED.</span>}
        {p.diff.length > 0 && (
          <button type="button" onClick={p.onClear} className="underline underline-offset-4 hover:text-text">
            Clear
          </button>
        )}
      </p>
      {p.diffError && (
        <p id="diff-error" className="t-body mt-1 font-bold text-red-ink">
          {p.diffError}
        </p>
      )}
    </div>
  );
}
