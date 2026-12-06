"use client";

import { useState, type ReactNode } from "react";
import type { DecisionRecord } from "@/lib/api";
import { Receipt, type ReceiptData } from "./Receipt";
import { ReceiptNeighbor } from "./ReceiptNeighbor";

/**
 * prev neighbor -> Receipt -> next neighbor, with shared hash hover (hovering a hash
 * highlights the same hash in the linked block). Owns the hover state.
 * `current` null renders field names only with `note`.
 */
export function ReceiptChain({
  prev,
  current,
  next,
  nextPendingText = "not yet written",
  prevEmptyText = "genesis or not loaded",
  note,
  linkBase = "/decision",
}: {
  prev?: DecisionRecord | null;
  current?: ReceiptData | null;
  next?: DecisionRecord | null;
  nextPendingText?: string;
  prevEmptyText?: string;
  note?: ReactNode;
  /** neighbors link to `${linkBase}/${evidence_id}`; pass "" to disable links */
  linkBase?: string;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const href = (d?: DecisionRecord | null) => (d && linkBase ? `${linkBase}/${encodeURIComponent(d.evidence_id)}` : undefined);
  return (
    <div className="mx-auto flex w-full max-w-[460px] flex-col">
      <ReceiptNeighbor
        direction="prev"
        evidenceId={prev?.evidence_id}
        verdict={prev?.verdict}
        hash={prev?.entry_hash}
        href={href(prev)}
        emptyText={current ? prevEmptyText : undefined}
        hoverHash={hover}
        onHoverHash={setHover}
      />
      <Receipt data={current} note={note} hoverHash={hover} onHoverHash={setHover} />
      <ReceiptNeighbor
        direction="next"
        evidenceId={next?.evidence_id}
        verdict={next?.verdict}
        hash={next?.prev_hash}
        href={href(next)}
        emptyText={current ? nextPendingText : undefined}
        hoverHash={hover}
        onHoverHash={setHover}
      />
    </div>
  );
}
