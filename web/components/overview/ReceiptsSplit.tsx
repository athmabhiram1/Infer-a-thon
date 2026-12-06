"use client";

import { ReceiptChain } from "@/components/receipt/ReceiptChain";
import { Section } from "@/components/ui/Section";
import { Reveal } from "@/components/ui/Reveal";
import { getDecisions } from "@/lib/api";
import { usePolling } from "@/lib/hooks";

const fetchLatest = () => getDecisions({ limit: 3 });

/** Latest real decision from /v1/decisions between its neighbors; field names only when none is available. */
export function ReceiptsSplit() {
  const { data } = usePolling(fetchLatest, 10_000);
  const items = data?.ok ? data.data.items : [];
  const latest = items[0] ?? null;
  const prev = items[1] ?? null;
  let note: string | undefined;
  if (!latest) {
    note = !data
      ? "field names only, values come from your run"
      : data.ok
        ? "field names only, values come from your run (the ledger is empty)"
        : "field names only, values come from your run (decision list unavailable)";
  }
  return (
    <Section variant="surface" labelledBy="receipts-title">
      <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
        <Reveal>
          <p className="t-label text-accent">Receipts</p>
          <h2 id="receipts-title" className="t-display-lg mt-3 font-display">
            Every verdict leaves a receipt.
          </h2>
          <p className="t-body-lg mt-5 max-w-[46ch] text-text-muted">
            Every decision receives an evidence ID and appends to a hash-chained ledger.
          </p>
        </Reveal>
        <ReceiptChain prev={prev} current={latest} next={null} note={note} />
      </div>
    </Section>
  );
}
