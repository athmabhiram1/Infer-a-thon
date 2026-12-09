"use client";
import { useId, useState } from "react";
import { Chip } from "@/components/ui/Chip";
import { cn } from "@/lib/cn";
import type { AgentLoop } from "@/lib/cockpit/client";
import { EM_DASH } from "@/lib/verdict";

/** Advisory agent trace, collapsed by default. Renders nothing when the API sent no agent_loop. */
export function AgentTraceRow({ agent }: { agent: AgentLoop | null | undefined }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!agent) return null;
  const skipped = "skipped" in agent;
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
          <span className="t-label text-text-dim">Agent trace</span>
          {skipped ? (
            <Chip tone="outline" mono>skipped</Chip>
          ) : agent.agreement === null ? null : (
            <Chip tone={agent.agreement ? "accent" : "outline"} mono>
              {agent.agreement ? "agreement" : "disagreement"}
            </Chip>
          )}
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
      <div id={id} hidden={!open} className="mt-3 space-y-3">
        {"skipped" in agent ? (
          <p className="t-mono-sm [overflow-wrap:anywhere]">skipped: {agent.skipped}</p>
        ) : (
          <>
            <p className="t-mono-sm text-text-muted">
              Advisory only. The gate verdict is final; neither the recompute nor the agent can change it.
            </p>
            {agent.suppressed && (
              <p className="t-mono-sm text-text-muted">
                suppressed: {agent.suppressed_reasons.length > 0 ? agent.suppressed_reasons.join(", ") : "yes"}
                {" "}(instruction-like text or secrets were removed before the model saw the diff)
              </p>
            )}
            <dl className="t-mono-sm grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
              <dt className="text-text-dim">gate verdict (final)</dt>
              <dd className="m-0">{agent.gate_verdict ?? EM_DASH}</dd>
              <dt className="text-text-dim">Python recompute</dt>
              <dd className="m-0">
                {agent.python_computed ?? EM_DASH}
                {agent.recompute_matches_gate === null ? "" : agent.recompute_matches_gate ? " (matches gate)" : " (differs from gate)"}
              </dd>
              <dt className="text-text-dim">agent proposed</dt>
              <dd className="m-0">{agent.agent_proposed ?? EM_DASH}</dd>
              <dt className="text-text-dim">reducer</dt>
              <dd className="m-0 [overflow-wrap:anywhere]">
                {agent.reducer ?? EM_DASH}
                {agent.reducer_reason ? ` (${agent.reducer_reason})` : ""}
              </dd>
              <dt className="text-text-dim">agreement</dt>
              <dd className="m-0">
                {agent.agreement === null ? EM_DASH : agent.agreement ? "agent = recompute" : "agent differs from recompute"}
              </dd>
              <dt className="text-text-dim">model</dt>
              <dd className="m-0 [overflow-wrap:anywhere]">{agent.model || EM_DASH}</dd>
              <dt className="text-text-dim">latency</dt>
              <dd className="m-0">{agent.latency_ms === null ? EM_DASH : `${Math.round(agent.latency_ms)} ms`}</dd>
            </dl>
            {agent.agreement === false && (
              <p className="t-mono-sm text-text-muted">The agent disagrees with the Python recompute. The gate verdict stands.</p>
            )}
            {agent.evidence_basis.length > 0 && (
              <div>
                <p className="t-label text-text-dim">recompute evidence</p>
                <ul className="t-mono-sm m-0 mt-1 list-none space-y-0.5 p-0">
                  {agent.evidence_basis.map((b, i) => (
                    <li key={i} className="[overflow-wrap:anywhere]">{b}</li>
                  ))}
                </ul>
              </div>
            )}
            <div>
              <p className="t-label text-text-dim">tool calls</p>
              {agent.trace.length > 0 ? (
                <ol className="t-mono-sm m-0 mt-1 list-none space-y-1 p-0">
                  {agent.trace.map((s, i) => (
                    <li key={`${s.step}-${i}`} className="border-l-2 border-line pl-3 [overflow-wrap:anywhere]">
                      <span className="text-text-dim">{s.step}.</span> {s.tool}
                      <span className="text-text-dim"> {s.ms === null ? "" : `${Math.round(s.ms)} ms`}</span>
                      {s.result_summary && <span className="block text-text-muted">{s.result_summary}</span>}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="t-mono-sm mt-1 text-text-muted">{EM_DASH} no tool calls.</p>
              )}
            </div>
            {agent.citations.length > 0 && (
              <div>
                <p className="t-label text-text-dim">citations</p>
                <ul className="t-mono-sm m-0 mt-1 list-none space-y-0.5 p-0">
                  {agent.citations.map((c, i) => (
                    <li key={i} className="[overflow-wrap:anywhere]">{c}</li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
