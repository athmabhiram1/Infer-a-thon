"use client";

import Link from "next/link";
import { Fragment, useEffect, useMemo, useState } from "react";
import { CopyButton } from "@/components/ui/CopyButton";
import { SourceLine } from "./SourceLine";
import { CountUp } from "@/components/ui/CountUp";
import { VerdictChip } from "@/components/ui/Chip";
import { Table, TableWrap, TBody, TD, TH, THead, TR, TRExpand } from "@/components/ui/Table";
import { formatCost, formatMs, getRecent, p95, sumKnown } from "@/lib/api";
import { usePolling } from "@/lib/hooks";
import { cn } from "@/lib/cn";
import { EM_DASH } from "@/lib/verdict";

/** Last decisions from /v1/_debug/recent (in-memory ring), polled every 2s, paused while the tab is hidden. */
export function RecentDecisions({ refreshKey }: { refreshKey: number }) {
  const { data, refresh } = usePolling(getRecent, 2000, { pauseWhenHidden: true });
  const [selected, setSelected] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  useEffect(() => {
    if (refreshKey > 0) refresh();
  }, [refreshKey, refresh]);

  // Identical inputs give identical evidence ids, so row identity is id + occurrence number (counted oldest first).
  const entries = useMemo(() => {
    if (!data?.ok) return [];
    const seen = new Map<string, number>();
    return data.data
      .map((e) => {
        const n = (seen.get(e.id) ?? 0) + 1;
        seen.set(e.id, n);
        return { ...e, rid: `${e.id}#${n}` };
      })
      .reverse();
  }, [data]);
  const stats = useMemo(
    () => ({
      count: entries.length,
      p95: p95(entries.map((e) => e.latency)),
      cost: sumKnown(entries.map((e) => e.cost)),
    }),
    [entries],
  );
  const selectedId = selected ?? entries[0]?.rid ?? null;

  return (
    <section aria-labelledby="recent-h" className="border-t border-line pt-6">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="recent-h" className="t-label text-text-dim">
          Recent decisions
        </h2>
        <span className="t-mono-sm text-text-dim">in-memory, last 20, refreshes every 2 s</span>
      </div>
      {!data && <p className="t-body py-6 text-text-muted">Loading{"\u2026"}</p>}
      {data && !data.ok && (
        <p className="t-body border-y border-line py-6 text-text-muted">
          {EM_DASH} recent decisions unavailable ({data.error}). Start the API with: docker compose up -d --build api
        </p>
      )}
      {data?.ok && entries.length === 0 && (
        <p className="t-body border-y border-line py-6 text-text-muted">{EM_DASH} no decisions since the API started. Run the gate to create one.</p>
      )}
      {entries.length > 0 && (
        <TableWrap>
          <Table>
            <caption className="sr-only">Recent gate decisions, newest first. Select a row to see reasons and metering.</caption>
            <THead>
              <tr>
                <TH className="pl-5">Verdict</TH>
                <TH>Evidence</TH>
                <TH>First reason</TH>
                <TH className="hidden md:table-cell">Served by</TH>
                <TH className="hidden md:table-cell text-right">Cost</TH>
                <TH className="text-right">Latency</TH>
              </tr>
            </THead>
            <TBody>
              {entries.map((e, i) => {
                const open = expanded === e.rid;
                return (
                  <Fragment key={e.rid}>
                    <TR
                      verdict={e.verdict}
                      selected={selectedId === e.rid}
                      expanded={open}
                      onClick={() => {
                        setSelected(e.rid);
                        setExpanded(open ? null : e.rid);
                      }}
                      aria-label={`${e.verdict ?? "unknown"} ${e.id}. ${open ? "Collapse" : "Expand"} details`}
                    >
                      <TD className="pl-5">
                        <VerdictChip verdict={e.verdict} />
                      </TD>
                      <TD mono>
                        {e.id ? (
                          <Link
                            href={`/decision/${encodeURIComponent(e.id)}`}
                            onClick={(ev) => ev.stopPropagation()}
                            onKeyDown={(ev) => ev.stopPropagation()}
                            className="font-medium text-accent underline underline-offset-4"
                          >
                            {e.id}
                          </Link>
                        ) : (
                          EM_DASH
                        )}
                        {e.source && (
                          <div className="mt-0.5">
                            <SourceLine source={e.source} label={false} stop className="text-text-muted" />
                          </div>
                        )}
                      </TD>
                      <TD className="max-w-[28ch] truncate text-text-muted" title={e.why[0]}>
                        {e.why[0] ?? EM_DASH}
                      </TD>
                      <TD mono className="hidden text-text-muted md:table-cell">
                        {e.served_by ?? EM_DASH}
                      </TD>
                      <TD mono className="hidden text-right md:table-cell">
                        {formatCost(e.cost, EM_DASH)}
                      </TD>
                      <TD mono className="text-right">
                        {formatMs(e.latency)}
                      </TD>
                    </TR>
                    <TRExpand open={open} colSpan={6}>
                      <div className="grid gap-4 md:grid-cols-2">
                        <div>
                          <p className="t-label text-text-dim">Reasons</p>
                          {e.why.length > 0 ? (
                            <ul className="t-mono-sm m-0 mt-1 list-none space-y-1 p-0">
                              {e.why.map((w, k) => (
                                <li key={k} className="[overflow-wrap:anywhere]">
                                  {w}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="t-body mt-1 text-text-muted">{EM_DASH}</p>
                          )}
                          {e.source && <SourceLine source={e.source} className="mt-3 block" stop />}
                          {e.id && (
                            <div className="mt-3">
                              <CopyButton value={e.id} label="Copy evidence id" ariaLabel={`Copy evidence id ${e.id}`} />
                            </div>
                          )}
                        </div>
                        <div className="min-w-0">
                          <p className="t-label text-text-dim">Metering</p>
                          {e.metering ? (
                            <pre className={cn("t-mono-sm mt-1 max-h-48 overflow-auto border border-line bg-bg p-3")}>{JSON.stringify(e.metering, null, 2)}</pre>
                          ) : (
                            <p className="t-body mt-1 text-text-muted">{EM_DASH} not metered for this decision.</p>
                          )}
                        </div>
                      </div>
                    </TRExpand>
                  </Fragment>
                );
              })}
            </TBody>
          </Table>
        </TableWrap>
      )}
      <dl className="t-mono-sm m-0 mt-3 flex flex-wrap gap-x-8 gap-y-1 text-text-muted">
        <div className="flex gap-2">
          <dt>count</dt>
          <dd className="m-0 text-text">
            <CountUp value={data?.ok ? stats.count : null} />
          </dd>
        </div>
        <div className="flex gap-2">
          <dt>p95 latency</dt>
          <dd className="m-0 text-text">{formatMs(stats.p95)}</dd>
        </div>
        <div className="flex gap-2">
          <dt>total known cost</dt>
          <dd className="m-0 text-text">{formatCost(stats.cost, EM_DASH)}</dd>
        </div>
      </dl>
    </section>
  );
}
