import Link from "next/link";
import { cn } from "@/lib/cn";
import { EM_DASH, VERDICT_GLYPH, VERDICT_TEXT, type Verdict } from "@/lib/verdict";
import { HashText, type HashHoverProps } from "./Receipt";

/**
 * Previous / next block next to a Receipt, joined to it by a 1px connector.
 * Leave `evidenceId` and `hash` undefined for an honest empty block; `emptyText` explains why.
 */
export function ReceiptNeighbor({
  direction,
  evidenceId,
  verdict,
  hash,
  href,
  emptyText,
  hoverHash,
  onHoverHash,
  className,
}: {
  direction: "prev" | "next";
  evidenceId?: string | null;
  verdict?: Verdict | null;
  /** the hash that links this block to the main receipt (prev: its entry_hash; next: its prev_hash) */
  hash?: string | null;
  href?: string;
  emptyText?: string;
  className?: string;
} & HashHoverProps) {
  const empty = !evidenceId;
  const connector = <span aria-hidden className="block h-6 w-px bg-line" />;
  const body = (
    <div
      className={cn(
        "t-mono-sm w-full border border-line px-4 py-3",
        empty ? "border-dashed text-text-dim" : "bg-transparent text-text-muted",
        href && !empty && "transition-colors hover:bg-surface",
      )}
    >
      <p className="t-label !text-[11px] text-text-dim">{direction === "prev" ? "previous block" : "next block"}</p>
      {empty ? (
        <p className="mt-1">{emptyText ?? EM_DASH}</p>
      ) : (
        <>
          <p className="mt-1 text-text [overflow-wrap:anywhere]">
            {verdict && (
              <span className={cn("mr-1.5", VERDICT_TEXT[verdict])} aria-label={verdict}>
                {VERDICT_GLYPH[verdict]}
              </span>
            )}
            {evidenceId}
          </p>
          <p className="mt-0.5">
            link <HashText hash={hash} hoverHash={hoverHash} onHoverHash={onHoverHash} />
          </p>
        </>
      )}
    </div>
  );
  return (
    <div className={cn("flex flex-col items-center", className)}>
      {direction === "next" && connector}
      {href && !empty ? (
        <Link href={href} className="block w-full">
          {body}
        </Link>
      ) : (
        body
      )}
      {direction === "prev" && connector}
    </div>
  );
}
