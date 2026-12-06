"use client";

import { Fragment, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Chip, VerdictChip } from "@/components/ui/Chip";
import { CopyButton } from "@/components/ui/CopyButton";
import { CountUp } from "@/components/ui/CountUp";
import { Container, Eyebrow } from "@/components/ui/Section";
import { Reveal } from "@/components/ui/Reveal";
import { Skeleton } from "@/components/ui/Skeleton";
import { Table, TableWrap, TBody, TD, TH, THead, TR, TRExpand } from "@/components/ui/Table";
import { OfflineNotice } from "@/components/ledger/OfflineNotice";
import { formatCost, formatMs } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { cn } from "@/lib/cn";
import { EM_DASH, VERDICTS, VERDICT_GLYPH, VERDICT_TEXT } from "@/lib/verdict";
import { fetchEvalReport, type EvalReport, type EvalRow } from "./evalsApi";

const RUN_COMMAND = "python scripts/run_eval.py --live --url http://localhost:8000/gate";

type Filter = "all" | "match" | "mismatch";

function caption(r: EvalReport): string {
  const when = r.generated_utc ?? EM_DASH;
  if (r.mode === "live") return `Live run against SIE Serverless. ${when}`;
  if (r.mode === "offline") return `Offline run. ${when}`;
  return `Run mode not reported. ${when}`;
}

export function EvalsView() {
  const { result, loading } = useApi(fetchEvalReport);
  return (
    <Container className="py-12 sm:py-20">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Eyebrow>Benchmark</Eyebrow>
          <h1 className="t-display-lg mt-2 font-display">Evaluation results</h1>
        </div>
        {result?.ok && <p className="t-mono-sm text-text-dim">{caption(result.data)}</p>}
      </header>

      <div className="mt-8">
        {(loading || !result) && <EvalsSkeleton />}
        {result && !result.ok && result.offline && <OfflineNotice what="The eval report" />}
        {result && !result.ok && !result.offline && result.status === 404 && (
          <div className="border border-dashed border-line px-5 py-8">
            <p className="t-headline font-display">No eval report yet.</p>
            <p className="t-body mt-2 text-text-muted">Run:</p>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <code className="t-mono break-all border border-line bg-bg px-3 py-2">{RUN_COMMAND}</code>
              <CopyButton value={RUN_COMMAND} label="Copy command" variant="secondary" />
            </div>
          </div>
        )}
        {result && !result.ok && !result.offline && result.status !== 404 && (
          <div role="alert" className="border border-line bg-surface px-5 py-4">
            <p className="t-body font-medium">{EM_DASH} The eval report could not be read.</p>
            <p className="t-mono-sm mt-1 text-text-dim">{result.error}</p>
          </div>
        )}
        {result?.ok && <Report report={result.data} />}
      </div>
    </Container>
  );
}

function EvalsSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading eval report" className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}

function Report({ report: r }: { report: EvalReport }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [open, setOpen] = useState<string | null>(null);
  const matches = r.rows.filter((x) => x.match).length;
  const mismatches = r.rows.length - matches;
  const shown = r.rows.filter((x) => (filter === "all" ? true : filter === "match" ? x.match : !x.match));
  const costKnown = r.cost.total_known !== null;
  return (
    <div className="space-y-10">
      <section aria-label="Summary" className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Tile label="Matches">
          <CountUp value={r.verdict_match} />
          <span className="text-text-dim">/{r.n ?? EM_DASH}</span>
        </Tile>
        <Tile label="p50 latency">
          <CountUp value={r.p50_ms} />
          {r.p50_ms !== null && <span className="text-text-dim"> ms</span>}
        </Tile>
        <Tile label="p95 latency">
          <CountUp value={r.p95_ms} />
          {r.p95_ms !== null && <span className="text-text-dim"> ms</span>}
        </Tile>
        <Tile label="Total known cost" sub={costKnown ? `${r.cost.unknown_rows ?? EM_DASH} rows unmetered` : r.cost.unknown_rows !== null ? `${r.cost.unknown_rows} of ${r.n ?? EM_DASH} rows unmetered` : undefined}>
          {costKnown ? formatCost(r.cost.total_known) : <span className="text-[20px] text-text-muted">not metered</span>}
        </Tile>
      </section>

      <div className="grid items-start gap-10 lg:grid-cols-12">
        <Reveal className="lg:col-span-4">
          <Confusion confusion={r.confusion} />
        </Reveal>

        <Reveal className="min-w-0 lg:col-span-8" delay={80}>
          <section aria-labelledby="cases-title">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
              <h2 id="cases-title" className="t-headline font-display">
                Labeled cases
              </h2>
              <div role="group" aria-label="Filter cases" className="flex gap-1">
                {(
                  [
                    ["all", `All ${r.rows.length}`],
                    ["match", `Matches ${matches}`],
                    ["mismatch", `Mismatches ${mismatches}`],
                  ] as const
                ).map(([key, label]) => (
                  <Button
                    key={key}
                    size="sm"
                    variant={filter === key ? "secondary" : "ghost"}
                    aria-pressed={filter === key}
                    onClick={() => setFilter(key)}
                  >
                    {label}
                  </Button>
                ))}
              </div>
            </div>
            {shown.length === 0 ? (
              <p className="t-body py-8 text-text-muted">
                {EM_DASH} {filter === "mismatch" ? "No mismatches in this report." : "No rows in this report."}
              </p>
            ) : (
              <TableWrap className="border-t-0">
                <Table>
                  <THead>
                    <tr>
                      <TH>Case</TH>
                      <TH className="hidden sm:table-cell">Set</TH>
                      <TH>Expected</TH>
                      <TH>Actual</TH>
                      <TH className="hidden sm:table-cell text-right">Latency</TH>
                    </tr>
                  </THead>
                  <TBody>
                    {shown.map((row, i) => (
                      <CaseRow key={row.id || i} row={row} index={i} open={open === row.id} onToggle={() => setOpen(open === row.id ? null : row.id)} />
                    ))}
                  </TBody>
                </Table>
              </TableWrap>
            )}
            <p className="t-mono-sm mt-3 text-text-dim">
              {r.rows_truncated ? "Rows are capped at 500 by the API; the list is truncated. " : ""}
              Expand a row to see its reason codes.
            </p>
          </section>
        </Reveal>
      </div>
    </div>
  );
}

function Tile({ label, sub, children }: { label: string; sub?: string; children: React.ReactNode }) {
  return (
    <div className="border border-line bg-surface p-4">
      <p className="t-label text-text-muted">{label}</p>
      <p className="t-display-lg mt-2 font-mono !text-[24px] !leading-[32px] sm:!text-[30px] sm:!leading-[36px] tabular-nums">{children}</p>
      <p className="t-mono-sm mt-1 min-h-4 text-text-dim">{sub ?? ""}</p>
    </div>
  );
}

function Confusion({ confusion }: { confusion: EvalReport["confusion"] }) {
  const has = Object.keys(confusion).length > 0;
  return (
    <section aria-labelledby="confusion-title" className="border border-line bg-surface p-4">
      <h2 id="confusion-title" className="t-headline font-display">
        Confusion matrix
      </h2>
      <p className="t-mono-sm mt-1 text-text-dim">Rows: expected. Columns: actual.</p>
      {!has ? (
        <p className="t-body mt-4 text-text-muted">{EM_DASH} The report carries no confusion counts.</p>
      ) : (
        <table className="t-mono mt-4 w-full border-collapse text-center tabular-nums">
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="t-label px-2 py-2 text-left text-text-dim">
                Exp \ Act
              </th>
              {VERDICTS.map((a) => (
                <th key={a} scope="col" className={cn("px-2 py-2", VERDICT_TEXT[a])} title={a}>
                  <span aria-hidden>{VERDICT_GLYPH[a]}</span> {a[0]}
                  <span className="sr-only">{a}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {VERDICTS.map((e) => (
              <tr key={e} className="border-b border-line last:border-b-0">
                <th scope="row" className={cn("whitespace-nowrap px-2 py-3 text-left", VERDICT_TEXT[e])}>
                  <span aria-hidden>{VERDICT_GLYPH[e]}</span> {e}
                </th>
                {VERDICTS.map((a) => {
                  const n = confusion[e]?.[a];
                  const diag = e === a;
                  return (
                    <td
                      key={a}
                      aria-label={`expected ${e}, actual ${a}: ${n ?? "unknown"}`}
                      className={cn("px-2 py-3", diag && "bg-accent-wash font-medium", !diag && n ? "font-medium text-text" : "text-text-dim")}
                    >
                      {n ?? EM_DASH}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function CaseRow({ row, index, open, onToggle }: { row: EvalRow; index: number; open: boolean; onToggle: () => void }) {
  const miss = !row.match;
  return (
    <Fragment>
      <TR verdict={row.actual} index={index} selected={miss} onClick={onToggle} expanded={open}>
        <TD mono className="[overflow-wrap:anywhere]">
          <span aria-hidden className="mr-1.5 inline-block w-3 text-text-dim">
            {open ? "\u25BE" : "\u25B8"}
          </span>
          {row.id || EM_DASH}
          {miss && (
            <Chip tone="accent" className="ml-2">
              mismatch
            </Chip>
          )}
        </TD>
        <TD mono className="hidden text-text-muted sm:table-cell">
          {row.set ?? EM_DASH}
        </TD>
        <TD>
          <VerdictChip verdict={row.expected} />
        </TD>
        <TD>
          <VerdictChip verdict={row.actual} />
        </TD>
        <TD mono className="hidden text-right sm:table-cell">
          {formatMs(row.latency_ms)}
        </TD>
      </TR>
      <TRExpand open={open} colSpan={5}>
        <dl className="t-mono-sm m-0 grid gap-x-6 gap-y-1 sm:grid-cols-[max-content_1fr]">
          <dt className="text-text-dim">expected</dt>
          <dd className="m-0">{row.expected ?? EM_DASH}</dd>
          <dt className="text-text-dim">actual</dt>
          <dd className="m-0">{row.actual ?? EM_DASH}</dd>
          <dt className="text-text-dim">latency</dt>
          <dd className="m-0">{formatMs(row.latency_ms)}</dd>
          <dt className="text-text-dim">cost</dt>
          <dd className="m-0">{formatCost(row.cost_usd)}</dd>
          <dt className="text-text-dim">why</dt>
          <dd className="m-0">
            {row.why.length === 0 ? (
              EM_DASH
            ) : (
              <ul className="m-0 list-none space-y-0.5 p-0">
                {row.why.map((w, i) => (
                  <li key={i} className="[overflow-wrap:anywhere]">
                    {w}
                  </li>
                ))}
              </ul>
            )}
          </dd>
        </dl>
      </TRExpand>
    </Fragment>
  );
}
