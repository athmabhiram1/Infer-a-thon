"use client";

import { Chip } from "@/components/ui/Chip";
import { Container, Eyebrow } from "@/components/ui/Section";
import { Reveal } from "@/components/ui/Reveal";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusDot } from "@/components/ui/StatusDot";
import { Table, TableWrap, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { OfflineNotice } from "@/components/ledger/OfflineNotice";
import { useApi } from "@/lib/hooks";
import { EM_DASH } from "@/lib/verdict";
import { fetchModels, type ModelRow, type ModelStatus } from "./modelsApi";

const GROUPS: Array<{ key: string; groups: string[]; title: string; blurb: string }> = [
  { key: "gate", groups: ["gate"], title: "Called on every /gate request", blurb: "These models are on the verdict path. Python reads their signals and decides." },
  { key: "advisory", groups: ["advisory", "script"], title: "Called by scripts or advisory", blurb: "Narration, advisory decide, and script paths. They never decide a verdict." },
  { key: "configured", groups: ["configured"], title: "Configured, not yet called", blurb: "Listed in rules.yaml. No code path calls them on a request yet." },
];

const STATUS: Record<ModelStatus, { label: string; tone: "accent" | "outline" | "neutral"; dot: "ready" | "unknown" }> = {
  loaded: { label: "loaded", tone: "accent", dot: "ready" },
  not_observed: { label: "not observed", tone: "outline", dot: "unknown" },
  unknown: { label: "unknown", tone: "neutral", dot: "unknown" },
};

function fmtProbed(s: string | null): string {
  if (!s) return EM_DASH;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toISOString().replace("T", " ").slice(0, 19) + "Z";
}

export function ModelsView() {
  const { result, loading } = useApi(fetchModels);
  const models = result?.ok ? result.data : [];
  const knownGroups = new Set(GROUPS.flatMap((g) => g.groups));
  const other = models.filter((m) => !m.group || !knownGroups.has(m.group));
  return (
    <Container className="py-12 sm:py-20">
      <header>
        <Eyebrow>SIE models</Eyebrow>
        <h1 className="t-display-lg mt-2 font-display">Models and where they are called</h1>
        <p className="t-body-lg mt-3 max-w-[62ch] text-text-muted">
          Status comes from the API: a model is loaded when the prewarm receipt or a real call has observed it since the API started.
        </p>
      </header>

      <div className="mt-10 space-y-14">
        {(loading || !result) && (
          <div aria-busy="true" aria-label="Loading models" className="space-y-3">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        )}
        {result && !result.ok && result.offline && <OfflineNotice what="The model list" />}
        {result && !result.ok && !result.offline && (
          <div role="alert" className="border border-line bg-surface px-5 py-4">
            <p className="t-body font-medium">{EM_DASH} The model list could not be read.</p>
            <p className="t-mono-sm mt-1 text-text-dim">{result.error}</p>
          </div>
        )}
        {result?.ok && models.length === 0 && <p className="t-body text-text-muted">{EM_DASH} The API returned no models.</p>}
        {result?.ok &&
          GROUPS.map((g) => {
            const rows = models.filter((m) => m.group !== null && g.groups.includes(m.group));
            return <Group key={g.key} title={g.title} blurb={g.blurb} rows={rows} />;
          })}
        {result?.ok && other.length > 0 && <Group title="Other" blurb="Models with a group this page does not know." rows={other} />}
      </div>
    </Container>
  );
}

function Group({ title, blurb, rows }: { title: string; blurb: string; rows: ModelRow[] }) {
  return (
    <Reveal as="section" rule>
      <h2 className="t-headline mt-4 font-display">{title}</h2>
      <p className="t-body mt-1 text-text-muted">{blurb}</p>
      {rows.length === 0 ? (
        <p className="t-mono-sm mt-4 text-text-dim">{EM_DASH} No models in this group.</p>
      ) : (
        <>
          <TableWrap className="mt-4 hidden md:block">
            <Table>
              <THead>
                <tr>
                  <TH>Model</TH>
                  <TH>SIE call</TH>
                  <TH>Purpose</TH>
                  <TH>Code path</TH>
                  <TH>Status</TH>
                  <TH>Last probed</TH>
                </tr>
              </THead>
              <TBody>
                {rows.map((m, i) => (
                  <TR key={`${m.role}-${m.id}`} index={i}>
                    <TD mono className="[overflow-wrap:anywhere]">
                      {m.id}
                      {m.role && <span className="t-mono-sm block text-text-dim">{m.role}</span>}
                    </TD>
                    <TD mono>{m.sie_call ?? EM_DASH}</TD>
                    <TD className="max-w-[28ch]">{m.purpose ?? EM_DASH}</TD>
                    <TD mono className="max-w-[26ch] text-text-muted [overflow-wrap:anywhere]">
                      {m.code_path ?? EM_DASH}
                    </TD>
                    <TD>
                      <StatusChip status={m.status} />
                    </TD>
                    <TD mono className="whitespace-nowrap text-text-muted">
                      {fmtProbed(m.last_probed_utc)}
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </TableWrap>
          <ul className="m-0 mt-4 list-none space-y-3 p-0 md:hidden">
            {rows.map((m) => (
              <li key={`${m.role}-${m.id}`} className="border border-line px-4 py-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="t-mono font-medium [overflow-wrap:anywhere]">{m.id}</p>
                  <StatusChip status={m.status} />
                </div>
                <dl className="t-mono-sm m-0 mt-2 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1">
                  <dt className="text-text-dim">call</dt>
                  <dd className="m-0">{m.sie_call ?? EM_DASH}</dd>
                  <dt className="text-text-dim">purpose</dt>
                  <dd className="m-0 font-sans text-[13px]">{m.purpose ?? EM_DASH}</dd>
                  <dt className="text-text-dim">code</dt>
                  <dd className="m-0 [overflow-wrap:anywhere]">{m.code_path ?? EM_DASH}</dd>
                  <dt className="text-text-dim">probed</dt>
                  <dd className="m-0">{fmtProbed(m.last_probed_utc)}</dd>
                </dl>
              </li>
            ))}
          </ul>
        </>
      )}
    </Reveal>
  );
}

function StatusChip({ status }: { status: ModelStatus }) {
  const s = STATUS[status];
  return (
    <Chip tone={s.tone}>
      <StatusDot state={s.dot} />
      {s.label}
    </Chip>
  );
}
