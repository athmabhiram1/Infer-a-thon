"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useHealth } from "@/components/shell/HealthProvider";
import { Container, Eyebrow } from "@/components/ui/Section";
import { parsePrUrl, prHref } from "@/lib/cockpit/github";
import { SAMPLE_DIFF } from "@/lib/cockpit/sample";
import { ModelsRail } from "./ModelsRail";
import { ProgressLine } from "./ProgressLine";
import { ReadinessLine } from "./ReadinessLine";
import { RecentDecisions } from "./RecentDecisions";
import { ResultPanel } from "./ResultPanel";
import { ScanPanel, type ScanMode } from "./ScanPanel";
import { usePrFetch } from "./usePrFetch";
import { budgetError, DEFAULT_BUDGET, useGateRun } from "./useGateRun";

export function Cockpit() {
  const health = useHealth();
  const { run, start, fail, reset } = useGateRun();
  const pr = usePrFetch();
  const loadPr = pr.load;
  const [mode, setMode] = useState<ScanMode>("pr");
  const [url, setUrl] = useState("");
  const [touched, setTouched] = useState(false);
  const [topKey, setTopKey] = useState(0);
  const autoFetched = useRef(false);
  const [diff, setDiff] = useState("");
  const [budget, setBudget] = useState(DEFAULT_BUDGET);
  const [sampleLoaded, setSampleLoaded] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const apiOffline = health.phase === "offline";
  const running = run.phase === "running";

  // pull a fresh row into the recent table the moment a run finishes
  useEffect(() => {
    if (run.phase === "done") setRefreshKey((k) => k + 1);
  }, [run]);

  /** keep ?pr= in step with the fetched card so the page URL is a shareable demo link */
  const syncUrl = useCallback((prUrl: string | null) => {
    const next = prUrl ? `${window.location.pathname}?pr=${encodeURIComponent(prUrl)}` : window.location.pathname;
    if (window.location.pathname + window.location.search !== next) window.history.replaceState(null, "", next);
  }, []);
  const doFetch = useCallback(
    async (raw: string) => {
      const parsed = parsePrUrl(raw);
      if (!parsed.ok) {
        setTouched(true);
        return;
      }
      reset();
      const data = await loadPr(parsed.url);
      if (data) syncUrl(prHref(data.source));
    },
    [loadPr, reset, syncUrl],
  );
  // shareable demo links: /cockpit?pr=<url> prefills and fetches once
  useEffect(() => {
    if (autoFetched.current) return;
    autoFetched.current = true;
    const q = new URLSearchParams(window.location.search).get("pr");
    if (!q) return;
    setMode("pr");
    setUrl(q);
    if (parsePrUrl(q).ok) void doFetch(q);
    else setTouched(true);
    // React strict mode (dev) unmounts and remounts once, and the fetch hook aborts on unmount: allow the second pass to refetch
    return () => {
      autoFetched.current = false;
    };
  }, [doFetch]);
  const onUrl = (v: string) => {
    setUrl(v);
    if (pr.state.phase !== "idle") {
      pr.clear(); // changing the link drops the card and cancels the fetch in flight
      syncUrl(null);
    }
    if (run.phase === "running") reset(); // and cancels a gate run in flight
  };
  const onMode = (m: ScanMode) => {
    if (m === mode) return;
    setMode(m);
    if (m === "diff") {
      pr.clear();
      syncUrl(null);
    }
  };
  const prRun = pr.state.phase === "ok" ? pr.state.data : null;
  const urlParsed = parsePrUrl(url);
  const urlHint = touched && !urlParsed.ok ? urlParsed.hint : null;

  const onRun = useCallback(() => {
    if (mode === "pr") {
      if (!prRun) return;
      const be = budgetError(budget);
      if (be) return fail(be, "budget");
      // only the link goes to /gate: the server re-fetches (cached) and records the verified source
      void start({ kind: "gate-pr", prUrl: prHref(prRun.source), diff: prRun.diff, budgetCents: parseInt(budget.trim(), 10) });
      return;
    }
    if (!diff.trim()) return fail("Paste a unified diff first, or load the synthetic sample.", "diff");
    const be = budgetError(budget);
    if (be) return fail(be, "budget");
    void start({ kind: "gate", diff, budgetCents: parseInt(budget.trim(), 10) });
  }, [mode, prRun, diff, budget, fail, start]);

  const onRecheck = useCallback(
    (proposalId: string) => {
      if (run.phase !== "done") return;
      void start(
        { kind: "recheck", diff: run.diff, budgetCents: run.budgetCents, proposalId },
        { evidence_id: run.verdict.evidence_id, verdict: run.verdict.verdict },
      );
    },
    [run, start],
  );

  const diffError = run.phase === "validation" && run.field === "diff" ? run.message : null;
  const budgetErr = run.phase === "validation" && run.field === "budget" ? run.message : null;

  return (
    <Container className="py-10 sm:py-14">
      <Eyebrow>Console</Eyebrow>
      <h1 className="t-display-lg mt-2 font-display">Cockpit</h1>
      <p className="t-body-lg mt-2 max-w-[62ch] text-text-muted">Gate a GitHub pull request link or a pasted diff, then read the verdict, the reasons and the receipt.</p>
      <div className="mt-6">
        <ReadinessLine />
      </div>
      <div className="mt-8 grid gap-6 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_264px]">
        <ScanPanel
          mode={mode}
          onMode={onMode}
          url={url}
          onUrl={onUrl}
          onUrlBlur={() => setTouched(url.trim() !== "")}
          urlHint={urlHint}
          pr={pr.state}
          knownLimit={pr.knownLimit}
          onFetch={() => {
            setTouched(true);
            void doFetch(url);
          }}
          onPickPr={(u) => {
            setUrl(u);
            setTouched(false);
            if (pr.state.phase !== "idle") {
              pr.clear();
              syncUrl(null);
            }
          }}
          topKey={topKey}
          diff={diff}
          onDiff={(v) => {
            setDiff(v);
            setSampleLoaded(false);
          }}
          budget={budget}
          onBudget={setBudget}
          onRun={onRun}
          onSample={() => {
            setDiff(SAMPLE_DIFF);
            setSampleLoaded(true);
            setTopKey((k) => k + 1);
          }}
          onClear={() => {
            setDiff("");
            setSampleLoaded(false);
          }}
          running={running}
          offline={apiOffline}
          sampleLoaded={sampleLoaded}
          diffError={diffError}
          budgetError={budgetErr}
        />
        <ResultPanel run={run} apiOffline={apiOffline} onRecheck={onRecheck} />
        <div className="lg:col-span-2 xl:col-span-1 xl:self-start">
          <ModelsRail />
        </div>
      </div>
      <div className="mt-10 space-y-10">
        <ProgressLine run={run} />
        <RecentDecisions refreshKey={refreshKey} />
      </div>
    </Container>
  );
}
