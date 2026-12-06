"use client";

import { useCallback, useEffect, useState } from "react";
import { useHealth } from "@/components/shell/HealthProvider";
import { Container, Eyebrow } from "@/components/ui/Section";
import { SAMPLE_DIFF } from "@/lib/cockpit/sample";
import { ModelsRail } from "./ModelsRail";
import { ProgressLine } from "./ProgressLine";
import { ReadinessLine } from "./ReadinessLine";
import { RecentDecisions } from "./RecentDecisions";
import { ResultPanel } from "./ResultPanel";
import { ScanPanel } from "./ScanPanel";
import { budgetError, DEFAULT_BUDGET, useGateRun } from "./useGateRun";

export function Cockpit() {
  const health = useHealth();
  const { run, start, fail } = useGateRun();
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

  const onRun = useCallback(() => {
    if (!diff.trim()) return fail("Paste a unified diff first, or load the synthetic sample.", "diff");
    const be = budgetError(budget);
    if (be) return fail(be, "budget");
    void start({ kind: "gate", diff, budgetCents: parseInt(budget.trim(), 10) });
  }, [diff, budget, fail, start]);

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
      <p className="t-body-lg mt-2 max-w-[62ch] text-text-muted">Send a diff through the live gate and read the verdict, the reasons and the receipt.</p>
      <div className="mt-6">
        <ReadinessLine />
      </div>
      <div className="mt-8 grid gap-6 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_264px]">
        <ScanPanel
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
        <div className="lg:col-span-2 xl:col-span-1">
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
