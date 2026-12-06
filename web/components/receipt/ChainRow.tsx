"use client";

import Link from "next/link";
import { cn } from "@/lib/cn";
import { EM_DASH, VERDICT_VAR, type Verdict } from "@/lib/verdict";
import { VerdictChip } from "@/components/ui/Chip";
import { SourceLine } from "@/components/cockpit/SourceLine";
import type { PrSource } from "@/lib/api";
import { HashText, type HashHoverProps } from "./Receipt";

export type ChainRowData = {
  seq?: number | null;
  ts?: string | null;
  evidence_id?: string | null;
  verdict?: Verdict | null;
  prev_hash?: string | null;
  entry_hash?: string | null;
  source?: PrSource | null;
};

/**
 * One block in the vertical ledger chain: continuous 1px line with a node, 4px verdict edge.
 * Rows are listed newest first, so the older block is the NEXT row down: hovering an entry_hash
 * highlights the matching prev_hash in the row above it (pass the same hoverHash state to all rows).
 */
export function ChainRow({
  row,
  href,
  first = false,
  last = false,
  index,
  hoverHash,
  onHoverHash,
}: { row: ChainRowData; href?: string; first?: boolean; last?: boolean; index?: number } & HashHoverProps) {
  const edge = row.verdict ? VERDICT_VAR[row.verdict] : "var(--line)";
  const id = row.evidence_id || EM_DASH;
  return (
    <li
      className={cn("relative grid grid-cols-[28px_1fr] gap-3", index !== undefined && "row-rise")}
      style={index !== undefined ? ({ "--d": `${Math.min(index, 20) * 60}ms` } as React.CSSProperties) : undefined}
    >
      <span aria-hidden className="relative block">
        <span className={cn("absolute left-[13px] w-px bg-line", first ? "top-6" : "top-0", last ? "bottom-auto h-6" : "bottom-0")} />
        <span className="absolute left-[7px] top-[18px] h-[13px] w-[13px] rounded-[2px] border border-accent bg-bg" />
      </span>
      <div className="mb-3 border border-line py-3 pl-4 pr-4" style={{ boxShadow: `inset 4px 0 0 ${edge}` }}>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="t-mono-sm text-text-dim">seq {row.seq ?? EM_DASH}</span>
          {href && row.evidence_id ? (
            <Link href={href} className="t-mono link-rule font-medium">
              {id}
            </Link>
          ) : (
            <span className="t-mono font-medium">{id}</span>
          )}
          <VerdictChip verdict={row.verdict} />
          <span className="t-mono-sm ml-auto text-text-dim">{row.ts ?? EM_DASH}</span>
        </div>
        {row.source && <SourceLine source={row.source} className="mt-2 block text-text-muted" />}
        <p className="t-mono-sm mt-2 flex flex-wrap gap-x-5 gap-y-1 text-text-muted">
          <span>
            prev <HashText hash={row.prev_hash} hoverHash={hoverHash} onHoverHash={onHoverHash} />
          </span>
          <span>
            entry <HashText hash={row.entry_hash} hoverHash={hoverHash} onHoverHash={onHoverHash} />
          </span>
        </p>
      </div>
    </li>
  );
}
