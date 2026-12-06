"use client";

import { useState } from "react";
import { ChainRow } from "@/components/receipt/ChainRow";
import { Table, TableWrap, TBody, TD, TH, THead, TR, TRExpand } from "@/components/ui/Table";
import { VerdictChip } from "@/components/ui/Chip";
import { CountUp } from "@/components/ui/CountUp";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/Button";
import type { Verdict } from "@/lib/verdict";

// SYNTHETIC kit data. Never shown outside /_kit.
const H = ["a1b2c3d4e5f60718293a4b5c6d7e8f90", "0f9e8d7c6b5a49382716f5e4d3c2b1a0", "11223344556677889900aabbccddeeff", "ffeeddccbbaa00998877665544332211"];
const CHAIN: Array<{ seq: number; id: string; v: Verdict | null; p: string | null; e: string }> = [
  { seq: 3, id: "ev_kit_0003", v: "RED", p: H[2], e: H[3] },
  { seq: 2, id: "ev_kit_0002", v: "YELLOW", p: H[1], e: H[2] },
  { seq: 1, id: "ev_kit_0001", v: "GREEN", p: H[0], e: H[1] },
  { seq: 0, id: "ev_kit_0000", v: null, p: null, e: H[0] },
];

export function KitChain() {
  const [hover, setHover] = useState<string | null>(null);
  return (
    <ol className="m-0 list-none p-0">
      {CHAIN.map((r, i) => (
        <ChainRow
          key={r.id}
          index={i}
          first={i === 0}
          last={i === CHAIN.length - 1}
          row={{ seq: r.seq, evidence_id: r.id, verdict: r.v, ts: "synthetic", prev_hash: r.p, entry_hash: r.e }}
          href={`/decision/${r.id}`}
          hoverHash={hover}
          onHoverHash={setHover}
        />
      ))}
    </ol>
  );
}

export function KitTable() {
  const [open, setOpen] = useState<string | null>("ev_kit_0002");
  return (
    <TableWrap>
      <Table>
        <THead>
          <tr>
            <TH>Evidence</TH>
            <TH>Verdict</TH>
            <TH>Latency</TH>
            <TH>Cost</TH>
          </tr>
        </THead>
        <TBody>
          {CHAIN.slice(0, 3).map((r, i) => (
            <TR key={r.id} verdict={r.v} index={i} selected={open === r.id} expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}>
              <TD mono>{r.id}</TD>
              <TD>
                <VerdictChip verdict={r.v} />
              </TD>
              <TD mono>{"\u2014"}</TD>
              <TD mono>not metered</TD>
            </TR>
          ))}
          {CHAIN.slice(0, 3).map((r) => (
            <TRExpand key={`x-${r.id}`} open={open === r.id} colSpan={4}>
              <pre className="t-mono-sm m-0 whitespace-pre-wrap">{JSON.stringify({ evidence_id: r.id, note: "synthetic kit sample" }, null, 2)}</pre>
            </TRExpand>
          ))}
        </TBody>
      </Table>
    </TableWrap>
  );
}

export function KitCountUp() {
  const [v, setV] = useState<number | null>(null);
  return (
    <div className="flex items-center gap-4">
      <span className="t-display-lg font-display">
        <CountUp value={v} />
      </span>
      <Button size="sm" variant="secondary" onClick={() => setV(1284)}>
        Arrive 1,284
      </Button>
      <Button size="sm" variant="ghost" onClick={() => setV(null)}>
        Reset to unknown
      </Button>
    </div>
  );
}

export function KitToast() {
  const toast = useToast();
  return (
    <Button size="sm" variant="secondary" onClick={() => toast("Copied \u2713")}>
      Fire toast
    </Button>
  );
}
