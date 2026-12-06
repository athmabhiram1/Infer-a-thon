"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Chip, VerdictChip } from "@/components/ui/Chip";
import { CopyButton } from "@/components/ui/CopyButton";
import { VerdictStamp } from "@/components/ui/VerdictStamp";
import {
  postSreApprove,
  postSreCheck,
  postSreRegate,
  type ApiFail,
  type SreCheck,
  type SreFinding,
  type SreRegate,
  type SreVerdict,
} from "@/lib/api";
import { cn } from "@/lib/cn";
import { asVerdict, EM_DASH } from "@/lib/verdict";
import { ApprovalRing, type RingState } from "./ApprovalRing";
import { SAMPLE_ENDPOINTSLICES_YAML, SAMPLE_SERVICES_YAML, SAMPLE_SOURCES, SAMPLE_WEBHOOK_YAML } from "./sample";

type Yaml = { webhook: string; services: string; slices: string };
const EMPTY: Yaml = { webhook: "", services: "", slices: "" };

type Approval =
  | { phase: "idle" }
  | { phase: "running"; token: string; expiresAt: number; totalMs: number }
  | { phase: "expired" }
  | { phase: "consumed" };

const STEPS = ["Paste YAML", "Check", "Approve (120 s)", "Re-gate"] as const;

/** Maps an API failure to a plain message. 503 on approval means the server has no approver configured. */
export function approvalMessage(r: ApiFail, what: "approve" | "regate"): string {
  if (r.offline || r.status === null) return "The API is not reachable. Start it with: docker compose up -d --build api";
  if (r.status === 503)
    return "Approval disabled. Set BATONGATE_APPROVER_ID and BATONGATE_APPROVER_TOKEN (and BATONGATE_BUILDER_ID, which must differ) in .env, then restart the API.";
  if (r.status === 403) return `Rejected (403): ${r.error}.`;
  if (r.status === 409) return `Not approvable (409): ${r.error}.`;
  return `${what === "approve" ? "Approval" : "Re-gate"} failed: ${r.error}.`;
}

function checkMessage(r: ApiFail): string {
  if (r.offline || r.status === null) return "The API is not reachable. Start it with: docker compose up -d --build api";
  if (r.status === 422) return `The API rejected the input (422): ${r.error}. All three fields need YAML text.`;
  return `Check failed: ${r.error}.`;
}

export function SreClient() {
  const [yaml, setYaml] = useState<Yaml>(EMPTY);
  const [sample, setSample] = useState(false);
  const [checking, setChecking] = useState(false);
  const [check, setCheck] = useState<SreCheck | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);

  // Credentials live in React state only. Never persisted, never logged, never put in a URL.
  const [approverId, setApproverId] = useState("");
  const [approverToken, setApproverToken] = useState("");
  const [approval, setApproval] = useState<Approval>({ phase: "idle" });
  const [approving, setApproving] = useState(false);
  const [regating, setRegating] = useState(false);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [regate, setRegate] = useState<SreRegate | null>(null);
  const [now, setNow] = useState(() => Date.now());

  // 120 s countdown driven by the ttl the API returned.
  const expiresAt = approval.phase === "running" ? approval.expiresAt : null;
  useEffect(() => {
    if (expiresAt === null) return;
    const tick = () => {
      const t = Date.now();
      setNow(t);
      if (t >= expiresAt) setApproval((a) => (a.phase === "running" ? { phase: "expired" } : a));
    };
    tick();
    const id = setInterval(tick, 200);
    return () => clearInterval(id);
  }, [expiresAt]);

  const resetResults = useCallback(() => {
    setCheck(null);
    setCheckError(null);
    setApproval({ phase: "idle" });
    setApprovalError(null);
    setRegate(null);
  }, []);

  const edit = (k: keyof Yaml) => (v: string) => {
    setYaml((y) => ({ ...y, [k]: v }));
    setSample(false);
    resetResults(); // evidence is bound to the exact input digest; any edit makes the old result stale
  };

  const inFlight = useRef(false);
  async function runCheck() {
    if (inFlight.current) return;
    inFlight.current = true;
    setChecking(true);
    resetResults();
    const r = await postSreCheck({ webhook_yaml: yaml.webhook, services_yaml: yaml.services, endpointslices_yaml: yaml.slices });
    if (r.ok) setCheck(r.data);
    else setCheckError(checkMessage(r));
    setChecking(false);
    inFlight.current = false;
  }

  async function approve() {
    if (!check) return;
    setApproving(true);
    setApprovalError(null);
    const r = await postSreApprove(check.evidence_id, true, approverId, approverToken);
    if (r.ok) {
      const totalMs = r.data.expires_in_seconds * 1000;
      const t = Date.now();
      setNow(t);
      setApproval({ phase: "running", token: r.data.approval_token, expiresAt: t + totalMs, totalMs });
    } else {
      setApprovalError(approvalMessage(r, "approve"));
    }
    setApproving(false);
  }

  async function runRegate() {
    if (!check || approval.phase !== "running") return;
    setRegating(true);
    setApprovalError(null);
    const r = await postSreRegate(
      { webhook_yaml: yaml.webhook, services_yaml: yaml.services, endpointslices_yaml: yaml.slices, evidence_id: check.evidence_id },
      approval.token,
      approverId,
      approverToken,
    );
    if (r.ok) {
      setRegate(r.data);
      setApproval({ phase: "consumed" });
      setApproverToken(""); // done with it
    } else {
      setApprovalError(approvalMessage(r, "regate"));
    }
    setRegating(false);
  }

  const ready = yaml.webhook.trim() && yaml.services.trim() && yaml.slices.trim();
  const approvable = check !== null && (check.verdict === "RED" || check.verdict === "YELLOW");
  const step = regate ? 4 : approval.phase === "running" || approval.phase === "expired" ? 3 : check ? 2 : ready ? 1 : 0;
  const ringState: RingState = approval.phase;
  const remainingMs = approval.phase === "running" ? Math.max(0, approval.expiresAt - now) : 0;
  const totalMs = approval.phase === "running" ? approval.totalMs : 120_000;
  const canApprove = approvable && approval.phase === "idle" && approverId.trim() !== "" && approverToken !== "" && !approving;

  return (
    <div>
      <ol aria-label="Steps" className="m-0 grid list-none grid-cols-2 gap-y-3 border-y border-line p-0 md:grid-cols-4">
        {STEPS.map((s, i) => {
          const done = i < step;
          const current = i === step || (i === 3 && step === 4);
          return (
            <li
              key={s}
              aria-current={current ? "step" : undefined}
              className={cn("flex items-center gap-3 py-3 pr-4 md:border-r md:border-line md:pl-4 md:first:pl-0 md:last:border-r-0", current && "text-text", !current && "text-text-muted")}
            >
              <span
                className={cn(
                  "t-mono-sm flex h-6 w-6 shrink-0 items-center justify-center rounded-sm border",
                  done ? "border-accent bg-accent text-on-accent" : current ? "border-accent text-accent" : "border-line text-text-dim",
                )}
              >
                {done ? "\u2713" : i + 1}
              </span>
              <span className={cn("t-body", current && "font-bold")}>{s}</span>
            </li>
          );
        })}
      </ol>

      <div className="mt-10 grid grid-cols-[minmax(0,1fr)] gap-12 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:gap-16">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="t-headline font-display">Inputs</h2>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setYaml({ webhook: SAMPLE_WEBHOOK_YAML, services: SAMPLE_SERVICES_YAML, slices: SAMPLE_ENDPOINTSLICES_YAML });
                setSample(true);
                resetResults();
              }}
            >
              Load synthetic sample
            </Button>
          </div>
          {sample && (
            <p className="t-mono-sm mt-2 border-l-2 border-accent pl-3 text-text-muted" data-testid="sample-note">
              Synthetic sample from the repo fixtures ({SAMPLE_SOURCES.webhook}, {SAMPLE_SOURCES.services},{" "}
              {SAMPLE_SOURCES.endpointslices}). Not a real cluster.
            </p>
          )}
          <YamlField id="webhook-yaml" label="Webhook configuration YAML" value={yaml.webhook} onChange={edit("webhook")} rows={9} />
          <YamlField id="services-yaml" label="Services YAML" value={yaml.services} onChange={edit("services")} rows={5} />
          <YamlField id="slices-yaml" label="EndpointSlices YAML" value={yaml.slices} onChange={edit("slices")} rows={5} />
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <Button onClick={runCheck} disabled={!ready || checking}>
              {checking ? "Checking\u2026" : "Check webhooks"}
            </Button>
            <span className="t-mono-sm text-text-dim">Read only. Nothing is applied to a cluster.</span>
          </div>
        </div>

        <div className="lg:border-l lg:border-line lg:pl-12">
          <h2 className="t-headline font-display">Result</h2>
          <div aria-live="polite" className="mt-4">
            {checkError && (
              <p role="alert" className="t-body border border-red p-3 text-text">
                {checkError}
              </p>
            )}
            {!check && !checkError && (
              <p className="t-body text-text-muted">
                {checking ? "Checking the webhooks against the inventory\u2026" : "No result yet. Fill the three fields, or load the synthetic sample, then press Check webhooks."}
              </p>
            )}
            {check && <CheckResult check={check} />}
          </div>

          {check && (
            <div className="mt-10 border-t border-line pt-6" data-section="approval">
              <h2 className="t-headline font-display">Approval</h2>
              {!approvable ? (
                <p className="t-body mt-2 text-text-muted">
                  {check.verdict === "GREEN"
                    ? "Nothing to approve. Every webhook checked has a ready backend."
                    : "Only RED or YELLOW checks can be approved. This one is " + check.verdict + "."}
                </p>
              ) : (
                <>
                  <p className="t-body mt-2 text-text-muted">
                    A second person approves with their own identity. Credentials stay in this page&rsquo;s memory and are never stored.
                    The approval is single use and lasts 120 seconds.
                  </p>
                  <div className="mt-5 flex flex-col gap-6 sm:flex-row sm:items-start">
                    <ApprovalRing state={ringState} remainingMs={remainingMs} totalMs={totalMs} />
                    <div className="min-w-0 flex-1 space-y-3">
                      <div>
                        <label htmlFor="approver-id" className="t-label text-text-muted">
                          Approver ID
                        </label>
                        <input
                          id="approver-id"
                          type="password"
                          autoComplete="off"
                          spellCheck={false}
                          value={approverId}
                          onChange={(e) => setApproverId(e.target.value)}
                          className="t-mono mt-1 h-10 w-full rounded-sm border border-line bg-bg px-3 text-text focus:border-accent"
                        />
                      </div>
                      <div>
                        <label htmlFor="approver-token" className="t-label text-text-muted">
                          Approver token
                        </label>
                        <input
                          id="approver-token"
                          type="password"
                          autoComplete="new-password"
                          spellCheck={false}
                          value={approverToken}
                          onChange={(e) => setApproverToken(e.target.value)}
                          className="t-mono mt-1 h-10 w-full rounded-sm border border-line bg-bg px-3 text-text focus:border-accent"
                        />
                      </div>
                      <div className="flex flex-wrap gap-3 pt-1">
                        <Button flat onClick={approve} disabled={!canApprove}>
                          {approving ? "Approving\u2026" : "Approve (single use)"}
                        </Button>
                        <Button
                          flat
                          variant="secondary"
                          onClick={runRegate}
                          disabled={approval.phase !== "running" || regating}
                        >
                          {regating ? "Re-gating\u2026" : "Re-gate"}
                        </Button>
                      </div>
                    </div>
                  </div>
                  {approval.phase === "expired" && (
                    <p role="status" className="t-body mt-4 text-text">
                      The approval expired after 120 seconds and cannot be used. Approve again to get a new one.
                      <Button className="ml-2" size="sm" variant="ghost" onClick={() => setApproval({ phase: "idle" })}>
                        Reset
                      </Button>
                    </p>
                  )}
                  {approval.phase === "consumed" && (
                    <p role="status" className="t-body mt-4 text-text-muted">
                      Approval consumed. A new approval is needed for another re-gate.
                    </p>
                  )}
                  {approvalError && (
                    <p role="alert" data-testid="approval-error" className="t-body mt-4 border border-red p-3 text-text">
                      {approvalError}
                    </p>
                  )}
                </>
              )}
              {regate && (
                <div className="mt-6 border border-line p-4" data-section="regate">
                  <p className="t-label text-text-muted">Re-gate result</p>
                  <div className="mt-2 flex items-center gap-3">
                    <VerdictBadge verdict={regate.verdict} />
                    <span className="t-mono-sm break-all text-text-muted">{regate.evidence_id}</span>
                  </div>
                  <Findings findings={regate.findings} />
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function YamlField({ id, label, value, onChange, rows }: { id: string; label: string; value: string; onChange: (v: string) => void; rows: number }) {
  return (
    <div className="mt-5">
      <label htmlFor={id} className="t-label text-text-muted">
        {label}
      </label>
      <textarea
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={rows}
        spellCheck={false}
        wrap="off"
        className="t-mono-sm mt-1 w-full resize-y overflow-x-auto rounded-sm border border-line bg-bg p-3 text-text focus:border-accent"
      />
    </div>
  );
}

function VerdictBadge({ verdict }: { verdict: SreVerdict }) {
  const v = asVerdict(verdict);
  return v ? <VerdictChip verdict={v} /> : <Chip tone="outline">{verdict}</Chip>;
}

function CheckResult({ check }: { check: SreCheck }) {
  const v = asVerdict(check.verdict);
  return (
    <div>
      <div className="flex items-center gap-4">
        {v ? (
          <VerdictStamp key={check.evidence_id} verdict={v} size="md" />
        ) : (
          <div className="flex h-28 w-28 flex-col items-center justify-center rounded-sm border-[3px] border-line text-text-muted">
            <span className="t-label">{check.verdict}</span>
            <span className="t-mono-sm">no verdict</span>
          </div>
        )}
        <div className="min-w-0">
          <p className="t-label text-text-muted">Evidence ID</p>
          <p className="t-mono break-all text-text">{check.evidence_id || EM_DASH}</p>
          {check.evidence_id && <CopyButton value={check.evidence_id} label="Copy ID" className="-ml-3.5" />}
        </div>
      </div>
      {check.verdict === "PARK" && (
        <p className="t-body mt-3 text-text-muted">PARK means no webhook could be judged, so there is no verdict to act on.</p>
      )}
      <Findings findings={check.findings} />
      <div className="mt-6 border border-line">
        <p className="t-label border-b border-line bg-surface px-3 py-2 text-text-muted">
          Dry-run fix {"\u00B7"} applied: {String(check.dry_run.applied)}
        </p>
        {check.dry_run.actions.length === 0 ? (
          <p className="t-body px-3 py-3 text-text-muted">No fix proposed. Nothing is applied by this app either way.</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {check.dry_run.actions.map((a, i) => (
              <li key={i} className="t-mono-sm border-b border-line px-3 py-2 last:border-b-0">
                {a.action}
                {a.value !== undefined && <span className="text-text-muted"> = {a.value}</span>}
                {a.applied !== undefined && <span className="text-text-muted"> (applied: {String(a.applied)})</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

const yn = (b: unknown) => (typeof b === "boolean" ? (b ? "yes" : "no") : EM_DASH);

function Findings({ findings }: { findings: SreFinding[] }) {
  if (findings.length === 0) return <p className="t-body mt-4 text-text-muted">No findings returned.</p>;
  return (
    <ul className="m-0 mt-5 list-none space-y-3 p-0">
      {findings.map((f, i) => {
        const name = typeof f.webhook === "string" ? f.webhook : EM_DASH;
        const reasons = Array.isArray(f.reasons) ? f.reasons.filter((x): x is string => typeof x === "string") : [];
        const v = asVerdict(f.verdict);
        return (
          <li key={`${name}-${i}`} className="border border-line p-3" data-finding>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="t-mono break-all text-text">{name}</span>
              {v ? <VerdictChip verdict={v} /> : <Chip tone="outline">{String(f.verdict ?? EM_DASH)}</Chip>}
            </div>
            <dl className="t-mono-sm m-0 mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-text-muted">
              <dt>failure_policy</dt>
              <dd className="m-0 text-text">{typeof f.failure_policy === "string" ? f.failure_policy : EM_DASH}</dd>
              <dt>missing_backend</dt>
              <dd className="m-0 text-text">{yn(f.missing_backend)}</dd>
              <dt>cert_ok</dt>
              <dd className="m-0 text-text">{yn(f.cert_ok)}</dd>
              <dt>excluded</dt>
              <dd className="m-0 text-text">{yn(f.excluded)}</dd>
            </dl>
            {reasons.length > 0 && (
              <ul className="t-body m-0 mt-2 list-disc pl-5 text-text-muted">
                {reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            )}
            {typeof f.parse_error === "string" && f.parse_error && (
              <p className="t-mono-sm mt-2 text-text">parse_error: {f.parse_error}</p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
