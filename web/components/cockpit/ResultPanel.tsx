"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { BatonTimeline } from "@/components/baton/BatonTimeline";
import { Chip } from "@/components/ui/Chip";
import { CopyButton } from "@/components/ui/CopyButton";
import { VerdictStamp } from "@/components/ui/VerdictStamp";
import { formatCost, formatMs } from "@/lib/api";
import { STATIONS } from "@/lib/stations";
import { EM_DASH } from "@/lib/verdict";
import { AdvisoryBlock } from "./AdvisoryBlock";
import { GhErrorView } from "./GhErrorView";
import { SourceLine } from "./SourceLine";
import { RemediationRow } from "./RemediationRow";
import { AgentTraceRow } from "./AgentTraceRow";
import { WouldPostRow } from "./WouldPostRow";
import { useIndicative } from "./ProgressLine";
import type { Run } from "./useGateRun";

const START_CMD = "docker compose up -d --build api";

function Message({ title, children, tone = "line" }: { title: string; children: ReactNode; tone?: "line" | "red" }) {
  return (
    <div className={tone === "red" ? "border-l-4 border-red pl-4" : ""}>
      <h3 className="t-headline font-display">{title}</h3>
      <div className="t-body mt-2 max-w-[60ch] text-text-muted">{children}</div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] items-baseline gap-x-4 border-b border-line py-2 last:border-b-0">
      <dt className="t-label text-text-dim">{label}</dt>
      <dd className="t-mono m-0 min-w-0 [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

export function ResultPanel({
  run,
  apiOffline,
  onRecheck,
}: {
  run: Run;
  apiOffline: boolean;
  onRecheck: (proposalId: string) => void;
}) {
  const ind = useIndicative(run);
  let body: ReactNode;
  if (run.phase === "running") {
    body = (
      <div>
        <p className="t-body font-bold">{run.kind === "recheck" ? "Re-checking with the proposal\u2026" : "Asking SIE and applying the rules\u2026"}</p>
        <p className="t-mono-sm mb-5 mt-1 text-text-muted">progress is indicative. It snaps to the real result when the API answers.</p>
        <BatonTimeline mode="live" compact stations={STATIONS} activeIndex={ind.active} states={ind.states} />
      </div>
    );
  } else if (run.phase === "done") {
    const v = run.verdict;
    body = (
      <div className="space-y-5">
        {run.failClosed && (
          <div role="alert" className="border border-red border-l-4 bg-bg p-4">
            <p className="t-label text-red-ink">Fail-closed, HTTP 503</p>
            <p className="t-body mt-1 font-bold">{v.why[0] ?? "The API refused to decide, so the merge is blocked."}</p>
            <p className="t-mono-sm mt-1 text-text-muted">The API returns a RED verdict whenever it cannot decide safely.</p>
          </div>
        )}
        {run.recheckOf && (
          <p className="t-mono-sm text-text-muted">
            Re-check of {run.recheckOf.evidence_id || EM_DASH}, which was {run.recheckOf.verdict}.
          </p>
        )}
        <div className="flex flex-wrap items-center gap-5">
          <VerdictStamp key={v.evidence_id || v.verdict} verdict={v.verdict} size="md" />
          <div className="min-w-0">
            <p className="t-label text-text-dim">evidence_id</p>
            <div className="flex flex-wrap items-center gap-2">
              <span className="t-mono [overflow-wrap:anywhere]">{v.evidence_id || EM_DASH}</span>
              {v.evidence_id && <CopyButton value={v.evidence_id} label="Copy" ariaLabel="Copy evidence id" />}
            </div>
            {v.source && <SourceLine source={v.source} className="mt-1 block" />}
            {v.evidence_id && !run.failClosed && (
              <Link href={`/decision/${encodeURIComponent(v.evidence_id)}`} className="t-body mt-1 inline-block font-bold text-accent underline underline-offset-4">
                Open receipt
              </Link>
            )}
          </div>
        </div>
        <section aria-label="Reasons">
          <h3 className="t-label mb-2 text-text-dim">Why</h3>
          {v.why.length > 0 ? (
            <ul className="t-mono m-0 list-none space-y-1 p-0">
              {v.why.map((w, i) => (
                <li key={i} className="border-l-2 border-line pl-3 [overflow-wrap:anywhere]">
                  {w}
                </li>
              ))}
            </ul>
          ) : (
            <p className="t-body text-text-muted">{EM_DASH} no reasons returned.</p>
          )}
        </section>
        <dl className="m-0 border-y border-line">
          <Field label="tests_to_run">
            {v.tests_to_run.length > 0 ? (
              <ul className="m-0 list-none space-y-0.5 p-0">
                {v.tests_to_run.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            ) : (
              EM_DASH
            )}
          </Field>
          <Field label="served_by">{v.served_by ?? EM_DASH}</Field>
          <Field label="cost_usd">{formatCost(v.cost_usd)}</Field>
          {v.cache?.hit && (
            <Field label="cache">hit, same head_sha {v.cache.head_sha ? v.cache.head_sha.slice(0, 7) : ""}, no new SIE calls</Field>
          )}
          <Field label="latency_ms">{run.verdict.latency_ms > 0 ? formatMs(v.latency_ms) : EM_DASH}</Field>
        </dl>
        <AdvisoryBlock summary={v.summary} advisory={v.advisory} />
        {v.remediation && <RemediationRow remediation={v.remediation} busy={false} onRecheck={onRecheck} />}
        <AgentTraceRow agent={v.agent_loop} />
        <WouldPostRow markdown={v.would_post} />
      </div>
    );
  } else if (run.phase === "offline" || (run.phase === "idle" && apiOffline)) {
    body = (
      <Message title="API offline">
        <p>The cockpit cannot reach the BatonGate API, so Run gate is disabled. Start it with:</p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <code className="t-mono border border-line bg-bg px-3 py-2">{START_CMD}</code>
          <CopyButton value={START_CMD} label="Copy" ariaLabel="Copy start command" />
        </div>
        {run.phase === "offline" && <p className="t-mono-sm mt-3">last error: {run.message}</p>}
      </Message>
    );
  } else if (run.phase === "ghError") {
    body = <GhErrorView error={run.error} />;
  } else if (run.phase === "error") {
    body = (
      <Message title="The API answered with an error" tone="red">
        <p className="t-mono">{run.status ? `HTTP ${run.status}` : "No status"}: {run.message}</p>
        <p className="mt-2">No verdict was produced, so nothing here counts as a pass.</p>
      </Message>
    );
  } else if (run.phase === "validation") {
    body = (
      <Message title="Check the input" tone="red">
        <p className="t-body font-bold text-text">{run.message}</p>
        <p className="mt-2">{run.field === "api" ? "The API rejected the request (validation)." : "Nothing was sent to the API."}</p>
      </Message>
    );
  } else {
    body = (
      <Message title="No run yet">
        <p>
          Fetch a public GitHub pull request by its link, or paste a unified diff, and press Run gate. Four SIE models give signals. Plain Python decides GREEN, YELLOW or RED, and
          the verdict gets an evidence ID in the hash-chained ledger.
        </p>
        <p className="mt-2">If a signal is missing the gate fails closed.</p>
      </Message>
    );
  }
  return (
    <section aria-labelledby="result-h" className="flex min-w-0 flex-col border border-line">
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 id="result-h" className="t-label text-text-dim">
          Result
        </h2>
        {run.phase === "done" && (
          <Chip tone="outline" mono>
            {run.kind === "recheck" ? "POST /gate/recheck" : "POST /gate"}
          </Chip>
        )}
      </div>
      <div className="min-h-[320px] flex-1 p-4" aria-live="polite" aria-busy={run.phase === "running"}>
        {body}
      </div>
    </section>
  );
}
