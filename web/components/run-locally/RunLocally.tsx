"use client";

import { useState } from "react";
import { useHealth } from "@/components/shell/HealthProvider";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { CopyButton } from "@/components/ui/CopyButton";
import { Reveal } from "@/components/ui/Reveal";
import { TD, TH, THead, TBody, TR, Table, TableWrap } from "@/components/ui/Table";
import { cn } from "@/lib/cn";
import { EM_DASH } from "@/lib/verdict";

type Shell = "bash" | "powershell";

type Step = { n: number; title: string; note?: string; bash: string; powershell: string };

const STEPS: readonly Step[] = [
  {
    n: 1,
    title: "Start the API",
    note: "Builds the image and starts the gate. Put SIE_API_KEY in .env first.",
    bash: "docker compose up -d --build api",
    powershell: "docker compose up -d --build api",
  },
  {
    n: 2,
    title: "Warm the models",
    note: "Writes the warm-up receipt the gate requires. Default API port is 8000. For port 8001 set BATONGATE_HEALTHZ_URL=http://localhost:8001/healthz first.",
    bash: "python scripts/prewarm.py",
    powershell: "python scripts/prewarm.py",
  },
  {
    n: 3,
    title: "Scan a diff",
    note: "Open the Cockpit and paste a diff or a public GitHub PR link, or call the gate directly. With a link the API fetches the diff itself.",
    bash: `curl -s localhost:8000/gate -H "content-type: application/json" -d '{"diff":"..."}'\n# or by PR link:\ncurl -s localhost:8000/gate -H "content-type: application/json" -d '{"pr_url":"https://github.com/fastapi/fastapi/pull/16802"}'`,
    powershell: `curl.exe -s localhost:8000/gate -H "content-type: application/json" -d '{\\"diff\\":\\"...\\"}'\n# or by PR link:\ncurl.exe -s localhost:8000/gate -H "content-type: application/json" -d '{\\"pr_url\\":\\"https://github.com/fastapi/fastapi/pull/16802\\"}'`,
  },
  {
    n: 4,
    title: "Verify the ledger and the evals",
    bash: "python scripts/verify_chain.py ledger/audit.jsonl\npython scripts/run_eval.py --live --url http://localhost:8000/gate",
    powershell:
      "python scripts/verify_chain.py ledger/audit.jsonl\npython scripts/run_eval.py --live --url http://localhost:8000/gate",
  },
];

const ENV: readonly { name: string; need: string; note: string }[] = [
  { name: "SIE_API_KEY", need: "required", note: "Set in .env. Never shown in this app." },
  { name: "GITHUB_TOKEN", need: "optional", note: "Raises the GitHub limit from 60 to 5,000 requests per hour, and is required for private repositories. Set in .env. Never shown in this app." },
  { name: "BATONGATE_API_PORT", need: "optional", note: "Host port for the API." },
  { name: "BATONGATE_APPROVER_ID", need: "optional", note: "Enables SRE approval." },
  { name: "BATONGATE_APPROVER_TOKEN", need: "optional", note: "Enables SRE approval. Never shown." },
  { name: "BATONGATE_CORS_ORIGINS", need: "optional", note: "Allowed browser origins." },
];

function allCommands(shell: Shell): string {
  return STEPS.map((s) => `# ${s.n}. ${s.title}\n${s[shell]}`).join("\n\n");
}

const SHELLS = ["bash", "powershell"] as const;
export function RunLocally() {
  const [shell, setShell] = useState<Shell>("bash");
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-12 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:gap-16">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
          <div role="tablist" aria-label="Shell" className="flex gap-1">
            {SHELLS.map((s) => (
              <button
                key={s}
                id={`shell-tab-${s}`}
                role="tab"
                type="button"
                aria-selected={shell === s}
                tabIndex={shell === s ? 0 : -1}
                onClick={() => setShell(s)}
                onKeyDown={(e) => {
                  const i = SHELLS.indexOf(s);
                  const to = e.key === "ArrowRight" ? (i + 1) % SHELLS.length : e.key === "ArrowLeft" ? (i + SHELLS.length - 1) % SHELLS.length : e.key === "Home" ? 0 : e.key === "End" ? SHELLS.length - 1 : -1;
                  if (to < 0) return;
                  e.preventDefault();
                  setShell(SHELLS[to]);
                  document.getElementById(`shell-tab-${SHELLS[to]}`)?.focus();
                }}
                className={cn(
                  "t-label h-9 rounded-sm border px-3.5 transition-colors",
                  shell === s ? "border-accent bg-accent-wash text-accent" : "border-transparent text-text-muted hover:text-text",
                )}
              >
                {s === "bash" ? "bash" : "PowerShell"}
              </button>
            ))}
          </div>
          <CopyButton value={() => allCommands(shell)} label="Copy all" variant="secondary" />
        </div>
        <ol className="m-0 list-none p-0" role="tabpanel">
          {STEPS.map((s, i) => (
            <li key={s.n}>
              <Reveal rule delay={i * 50} className="py-6">
                <div className="flex items-baseline gap-3">
                  <span className="t-mono text-text-dim">{String(s.n).padStart(2, "0")}</span>
                  <h2 className="t-headline font-display">{s.title}</h2>
                </div>
                {s.note && <p className="t-body mt-2 max-w-[62ch] text-text-muted">{s.note}</p>}
                <div className="mt-3 flex items-stretch border border-line bg-surface">
                  <pre className="t-mono m-0 min-w-0 flex-1 overflow-x-auto px-4 py-3 text-text">
                    <code>{s[shell]}</code>
                  </pre>
                  <div className="flex items-start border-l border-line p-1.5">
                    <CopyButton value={s[shell]} ariaLabel={`Copy step ${s.n}`} />
                  </div>
                </div>
              </Reveal>
            </li>
          ))}
        </ol>
      </div>

      <div className="space-y-12">
        <SetupCheck />
        <div>
          <h2 className="t-headline font-display">Environment</h2>
          <p className="t-body mt-2 text-text-muted">These are the only variables this guide uses.</p>
          <TableWrap className="mt-4">
            <Table>
              <THead>
                <tr>
                  <TH>Variable</TH>
                  <TH>Need</TH>
                  <TH>Notes</TH>
                </tr>
              </THead>
              <TBody>
                {ENV.map((v) => (
                  <TR key={v.name}>
                    <TD mono className="break-all">
                      {v.name}
                    </TD>
                    <TD>{v.need}</TD>
                    <TD>{v.note}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </TableWrap>
        </div>
      </div>
    </div>
  );
}

function SetupCheck() {
  const { phase, health, refresh, updatedAt } = useHealth();
  const checking = phase === "checking";
  const up = phase === "up" || phase === "ready";
  const rows: { key: string; label: string; pass: boolean; value: string }[] = [
    { key: "api_up", label: "API reachable", pass: up, value: up ? "yes" : EM_DASH },
    { key: "loaded", label: "Warm-up receipt loaded", pass: up && health?.loaded === true, value: up ? String(health?.loaded === true) : EM_DASH },
    {
      key: "warm_ms",
      label: "Warm-up time",
      pass: up && typeof health?.warm_ms === "number",
      value: up && typeof health?.warm_ms === "number" ? `${Math.round(health.warm_ms).toLocaleString("en-US")} ms` : EM_DASH,
    },
    {
      key: "prewarm_models",
      label: "Prewarmed models",
      pass: up && (health?.prewarm_models?.length ?? 0) > 0,
      value: up && health?.prewarm_models?.length ? `${health.prewarm_models.length} models` : EM_DASH,
    },
  ];
  return (
    <div className="border border-line p-5" aria-live="polite">
      <div className="flex items-center justify-between gap-3">
        <h2 className="t-headline font-display">Check my setup</h2>
        <Button variant="ghost" size="sm" onClick={refresh}>
          Re-check
        </Button>
      </div>
      <p className="t-mono-sm mt-1 text-text-dim">
        {checking ? "Checking /healthz\u2026" : `Live from /healthz${updatedAt ? ` \u00B7 ${new Date(updatedAt).toLocaleTimeString()}` : ""}`}
      </p>
      <ul className="m-0 mt-4 list-none p-0">
        {rows.map((r) => (
          <li key={r.key} className="flex items-center justify-between gap-3 border-t border-line py-3" data-check={r.key} data-pass={r.pass}>
            <span className="flex items-center gap-3">
              <span aria-hidden className={cn("t-mono w-4", r.pass ? "text-accent" : "text-text-dim")}>
                {checking ? "\u00B7" : r.pass ? "\u2713" : "\u2715"}
              </span>
              <span>
                <span className="t-body text-text">{r.label}</span>
                <span className="t-mono-sm block text-text-dim">{r.key}</span>
              </span>
            </span>
            <span className="t-mono-sm text-right text-text-muted">
              {checking ? EM_DASH : r.value}
              <span className="sr-only">{r.pass ? " pass" : " fail"}</span>
            </span>
          </li>
        ))}
      </ul>
      {up && health?.prewarm_models && health.prewarm_models.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5 border-t border-line pt-3">
          {health.prewarm_models.map((m) => (
            <Chip key={m} tone="outline" mono>
              {m}
            </Chip>
          ))}
        </div>
      )}
      {phase === "offline" && (
        <p className="t-body mt-3 border-t border-line pt-3 text-text-muted">
          The API is not answering. Run step 1, then re-check.
        </p>
      )}
      {phase === "up" && (
        <p className="t-body mt-3 border-t border-line pt-3 text-text-muted">The API is up but not warmed. Run step 2.</p>
      )}
    </div>
  );
}
