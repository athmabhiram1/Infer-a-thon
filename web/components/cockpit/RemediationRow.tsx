"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { cn } from "@/lib/cn";
import type { Remediation } from "@/lib/api";
import { EM_DASH } from "@/lib/verdict";

type Parsed = {
  status: string;
  testFile: string | null;
  tail: string;
  passed: number | null;
  failed: number | null;
  reason: string | null;
  proposalId: string | null;
};

function parse(r: Remediation): Parsed {
  const py = r.pytest && typeof r.pytest === "object" ? (r.pytest as Record<string, unknown>) : {};
  return {
    status: typeof r.status === "string" ? r.status : "unknown",
    testFile: typeof r.test_file === "string" && r.test_file ? r.test_file : null,
    tail: typeof py.tail === "string" ? py.tail : "",
    passed: typeof py.passed === "number" ? py.passed : null,
    failed: typeof py.failed === "number" ? py.failed : null,
    reason: typeof r.reason === "string" && r.reason ? r.reason : null,
    proposalId: typeof r.proposal_id === "string" && r.proposal_id ? r.proposal_id : null,
  };
}

/** Remediation proposal, collapsed by default. Re-check is enabled only for a server-verified proposal. */
export function RemediationRow({
  remediation,
  busy,
  onRecheck,
}: {
  remediation: Remediation;
  busy: boolean;
  onRecheck: (proposalId: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const p = parse(remediation);
  const canRecheck = p.status === "verified" && p.proposalId !== null;
  return (
    <div className="border-t border-line pt-4">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-3 rounded-sm text-left"
      >
        <span className="flex items-center gap-3">
          <span className="t-label text-text-dim">Remediation proposal</span>
          <Chip tone={p.status === "verified" ? "accent" : "outline"} mono>
            {p.status}
          </Chip>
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
        <dl className="t-mono-sm grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-text-dim">status</dt>
          <dd className="m-0">{p.status}</dd>
          <dt className="text-text-dim">test_file</dt>
          <dd className="m-0 [overflow-wrap:anywhere]">{p.testFile ?? EM_DASH}</dd>
          <dt className="text-text-dim">pytest</dt>
          <dd className="m-0">{p.passed === null && p.failed === null ? EM_DASH : `${p.passed ?? 0} passed, ${p.failed ?? 0} failed`}</dd>
          {p.reason && (
            <>
              <dt className="text-text-dim">reason</dt>
              <dd className="m-0 [overflow-wrap:anywhere]">{p.reason}</dd>
            </>
          )}
        </dl>
        <div>
          <p className="t-label text-text-dim">pytest tail</p>
          <pre className="t-mono-sm mt-1 max-h-48 overflow-auto whitespace-pre-wrap border border-line bg-bg p-3 [overflow-wrap:anywhere]">
            {p.tail || EM_DASH}
          </pre>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button variant="secondary" size="sm" disabled={!canRecheck || busy} onClick={() => p.proposalId && onRecheck(p.proposalId)}>
          Re-check with proposal
        </Button>
        {!canRecheck && (
          <span className="t-mono-sm text-text-muted">
            {p.status === "verified" ? "no proposal id returned" : "Disabled: only a verified proposal can be re-checked."}
          </span>
        )}
      </div>
    </div>
  );
}
