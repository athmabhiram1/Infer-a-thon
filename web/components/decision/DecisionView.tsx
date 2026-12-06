"use client";

import Link from "next/link";
import { useState } from "react";
import { Receipt } from "@/components/receipt/Receipt";
import { ReceiptNeighbor } from "@/components/receipt/ReceiptNeighbor";
import { ButtonLink } from "@/components/ui/Button";
import { CopyButton } from "@/components/ui/CopyButton";
import { Container, Eyebrow } from "@/components/ui/Section";
import { VerdictStamp } from "@/components/ui/VerdictStamp";
import { SourceLine } from "@/components/cockpit/SourceLine";
import { bundleOf, type DecisionDetail } from "@/components/ledger/ledgerApi";
import { EM_DASH } from "@/lib/verdict";

const href = (id: string) => `/decision/${encodeURIComponent(id)}`;

export function DecisionView({ detail, prev, next }: { detail: DecisionDetail; prev: DecisionDetail | null; next: DecisionDetail | null }) {
  const [hover, setHover] = useState<string | null>(null);
  const bundle = () => JSON.stringify(bundleOf(detail), null, 2);
  return (
    <Container className="py-12 sm:py-20">
      <Link href="/cockpit" className="t-mono-sm link-rule text-text-muted">
        ← Back to cockpit
      </Link>
      <div className="mt-6 grid items-start gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
        <div>
          <Eyebrow>Decision{detail.seq !== null ? ` · seq ${detail.seq}` : ""}</Eyebrow>
          <h1 className="t-display-lg mt-2 break-all font-display !text-[32px] sm:!text-[40px]">{detail.evidence_id}</h1>
          <div className="mt-6">
            <VerdictStamp key={detail.verdict ?? "none"} verdict={detail.verdict} size="md" />
          </div>
          <dl className="t-mono-sm m-0 mt-6 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1.5">
            <dt className="text-text-dim">input_sha256</dt>
            <dd className="m-0 [overflow-wrap:anywhere]">{detail.input_sha256 ?? EM_DASH}</dd>
            {detail.source && (
              <>
                <dt className="text-text-dim">source</dt>
                <dd className="m-0">
                  <SourceLine source={detail.source} label={false} />
                </dd>
              </>
            )}
            <dt className="text-text-dim">recorded</dt>
            <dd className="m-0">{detail.ts ?? EM_DASH}</dd>
          </dl>
          <p className="t-body mt-4 max-w-[46ch] text-text-muted">
            The ledger stores a hash of the input, never the diff itself. The bundle below carries the same fields as this receipt.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <CopyButton value={bundle} label="Copy bundle" variant="secondary" size="md" ariaLabel="Copy decision bundle as JSON" />
            <ButtonLink href="/ledger" variant="ghost">
              Open ledger
            </ButtonLink>
          </div>
        </div>

        <div className="mx-auto flex w-full max-w-[460px] flex-col">
          <ReceiptNeighbor
            direction="prev"
            evidenceId={detail.prev?.evidence_id}
            verdict={prev?.verdict}
            hash={detail.prev?.entry_hash}
            href={detail.prev ? href(detail.prev.evidence_id) : undefined}
            emptyText="first listed decision"
            hoverHash={hover}
            onHoverHash={setHover}
          />
          <Receipt data={detail} hoverHash={hover} onHoverHash={setHover} />
          <ReceiptNeighbor
            direction="next"
            evidenceId={detail.next?.evidence_id}
            verdict={next?.verdict}
            hash={next?.prev_hash}
            href={detail.next ? href(detail.next.evidence_id) : undefined}
            emptyText="latest listed decision"
            hoverHash={hover}
            onHoverHash={setHover}
          />
        </div>
      </div>
    </Container>
  );
}
