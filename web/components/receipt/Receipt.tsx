"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { formatCost, formatMs, shortHash } from "@/lib/api";
import { EM_DASH, VERDICT_GLYPH, VERDICT_TEXT, type Verdict } from "@/lib/verdict";

export type ReceiptData = {
  evidence_id?: string | null;
  verdict?: Verdict | null;
  why?: string[] | null;
  served_by?: string | null;
  cost_usd?: number | null;
  latency_ms?: number | null;
  prev_hash?: string | null;
  entry_hash?: string | null;
};

export type HashHoverProps = {
  /** the hash currently hovered anywhere in the chain; matching hashes highlight */
  hoverHash?: string | null;
  onHoverHash?: (hash: string | null) => void;
};

export function HashText({ hash, hoverHash, onHoverHash, className }: { hash: string | null | undefined } & HashHoverProps & { className?: string }) {
  if (!hash) return <span className={className}>{EM_DASH}</span>;
  const on = hoverHash === hash;
  return (
    <span
      title={hash}
      tabIndex={0}
      onMouseEnter={() => onHoverHash?.(hash)}
      onMouseLeave={() => onHoverHash?.(null)}
      onFocus={() => onHoverHash?.(hash)}
      onBlur={() => onHoverHash?.(null)}
      className={cn("rounded-[1px] px-0.5 transition-colors duration-150", on && "bg-accent-wash text-text", className)}
    >
      {shortHash(hash)}
    </span>
  );
}

function Field({ name, children, tall = false }: { name: string; children: ReactNode; tall?: boolean }) {
  return (
    <div className={cn("flex gap-2", tall ? "items-start" : "items-baseline")}>
      <dt className="shrink-0 text-text-muted">{name}</dt>
      <span aria-hidden className={cn("min-w-3 flex-1 border-b border-dotted border-text-dim", tall ? "mt-[14px] self-start" : "mb-[3px] self-end")} />
      <dd className="m-0 min-w-0 max-w-[70%] text-right text-text [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

/**
 * Till-receipt record. Every field is optional: unknown renders an em dash, never a made-up value.
 * `note` renders as a caption under the receipt (e.g. "field names only, values come from your run").
 */
export function Receipt({
  data,
  note,
  hoverHash,
  onHoverHash,
  className,
}: { data?: ReceiptData | null; note?: ReactNode; className?: string } & HashHoverProps) {
  const d = data ?? {};
  const why = d.why ?? [];
  const hover = { hoverHash, onHoverHash };
  return (
    <article className={cn("receipt t-mono my-[6px] border-x border-line px-5 py-7", className)} aria-label="Decision receipt">
      <dl className="m-0 space-y-2">
        <Field name="evidence_id">{d.evidence_id || EM_DASH}</Field>
        <Field name="verdict">
          {d.verdict ? (
            <span className={cn("font-medium", VERDICT_TEXT[d.verdict])}>
              <span aria-hidden>{VERDICT_GLYPH[d.verdict]}</span> {d.verdict}
            </span>
          ) : (
            EM_DASH
          )}
        </Field>
        <Field name="why" tall>
          {why.length > 0 ? (
            <ul className="m-0 list-none space-y-0.5 p-0">
              {why.map((w, i) => (
                <li key={`${w}-${i}`}>{w}</li>
              ))}
            </ul>
          ) : (
            EM_DASH
          )}
        </Field>
        <Field name="served_by">{d.served_by || EM_DASH}</Field>
        <Field name="cost_usd">{d.cost_usd === null || d.cost_usd === undefined ? EM_DASH : formatCost(d.cost_usd)}</Field>
        <Field name="latency_ms">{d.latency_ms === null || d.latency_ms === undefined ? EM_DASH : formatMs(d.latency_ms)}</Field>
        <Field name="prev_hash">
          <HashText hash={d.prev_hash} {...hover} />
        </Field>
        <Field name="entry_hash">
          <HashText hash={d.entry_hash} {...hover} />
        </Field>
      </dl>
      {note && <p className="t-mono-sm mt-5 border-t border-dashed border-line pt-3 text-text-dim">{note}</p>}
    </article>
  );
}
