"use client";

import { useCallback, useEffect, useState } from "react";
import { ChainRow } from "@/components/receipt/ChainRow";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Skeleton } from "@/components/ui/Skeleton";
import { Container, Eyebrow } from "@/components/ui/Section";
import { Reveal } from "@/components/ui/Reveal";
import { shortHash, type ApiResult } from "@/lib/api";
import { EM_DASH } from "@/lib/verdict";
import { fetchDecisions, fetchVerify, type ChainVerify, type Decision } from "./ledgerApi";
import { OfflineNotice } from "./OfflineNotice";

const PAGE = 25;

export function LedgerView() {
  const [items, setItems] = useState<Decision[]>([]);
  const [head, setHead] = useState<string | null>(null);
  const [cursor, setCursor] = useState<number | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "offline" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [moreBusy, setMoreBusy] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [verify, setVerify] = useState<ApiResult<ChainVerify> | null>(null);
  const [verifying, setVerifying] = useState(false);

  const loadFirst = useCallback(async () => {
    setState("loading");
    const r = await fetchDecisions(PAGE);
    if (r.ok) {
      setItems(r.data.items);
      setHead(r.data.head_hash);
      setCursor(r.data.next_before_seq);
      setState("ok");
    } else {
      setError(r.error);
      setState(r.offline ? "offline" : "error");
    }
  }, []);

  useEffect(() => {
    void loadFirst();
  }, [loadFirst]);

  const loadOlder = async () => {
    if (cursor === null) return;
    setMoreBusy(true);
    setMoreError(null);
    const r = await fetchDecisions(PAGE, cursor);
    if (r.ok) {
      setItems((prev) => {
        const seen = new Set(prev.map((d) => `${d.seq}:${d.evidence_id}`));
        return [...prev, ...r.data.items.filter((d) => !seen.has(`${d.seq}:${d.evidence_id}`))];
      });
      setCursor(r.data.next_before_seq);
    } else {
      setMoreError(r.error);
    }
    setMoreBusy(false);
  };

  const runVerify = async () => {
    setVerifying(true);
    setVerify(await fetchVerify());
    setVerifying(false);
  };

  return (
    <Container className="max-w-[1040px] py-12 sm:py-20">
      <header className="flex flex-wrap items-end justify-between gap-6 border-b border-line pb-6">
        <div>
          <Eyebrow>Append-only</Eyebrow>
          <h1 className="t-display-lg mt-2 font-display">Hash-chain ledger</h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <span className="t-mono-sm border border-line bg-surface px-3 py-2" title={head ?? undefined}>
            Head: {head ? shortHash(head) : EM_DASH}
          </span>
          <Button onClick={runVerify} disabled={verifying || state === "offline"}>
            {verifying ? "Verifying…" : "Verify chain"}
          </Button>
        </div>
      </header>

      <div aria-live="polite" className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 border border-line bg-surface px-4 py-3">
        <VerifyResult result={verify} verifying={verifying} />
      </div>
      <p className="t-mono-sm mt-2 text-text-dim">Newest first. Only gate decisions are listed; the chain check reads every ledger row.</p>

      <div className="mt-8">
        {state === "loading" && (
          <div className="space-y-3" aria-busy="true" aria-label="Loading ledger">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-[76px]" />
            ))}
          </div>
        )}
        {state === "offline" && <OfflineNotice what="The ledger" />}
        {state === "error" && (
          <div role="alert" className="border border-line bg-surface px-5 py-4">
            <p className="t-body font-medium">{EM_DASH} The ledger could not be read.</p>
            <p className="t-mono-sm mt-1 text-text-dim">{error}</p>
            <Button variant="secondary" size="sm" className="mt-3" onClick={() => void loadFirst()}>
              Try again
            </Button>
          </div>
        )}
        {state === "ok" && items.length === 0 && (
          <div className="border border-dashed border-line px-5 py-8">
            <p className="t-display-lg font-display text-text-dim">{EM_DASH}</p>
            <p className="t-body mt-2 max-w-[60ch] text-text-muted">
              No decisions yet. The ledger file is empty or missing. Run a scan from the cockpit and its receipt will appear here.
            </p>
          </div>
        )}
        {state === "ok" && items.length > 0 && (
          <>
            <ol className="m-0 list-none p-0">
              {items.map((d, i) => (
                <ChainRow
                  key={`${d.seq}-${d.evidence_id}`}
                  row={d}
                  href={`/decision/${encodeURIComponent(d.evidence_id)}`}
                  first={i === 0}
                  last={i === items.length - 1 && cursor === null}
                  index={i < PAGE ? i : undefined}
                  hoverHash={hover}
                  onHoverHash={setHover}
                />
              ))}
            </ol>
            <div className="mt-4 flex flex-wrap items-center gap-4 pl-10">
              {cursor !== null ? (
                <Button variant="secondary" onClick={loadOlder} disabled={moreBusy}>
                  {moreBusy ? "Loading…" : "Load older"}
                </Button>
              ) : (
                <Reveal rise={false}>
                  <p className="t-mono-sm text-text-dim">Start of the listed chain. {items.length} decision{items.length === 1 ? "" : "s"} shown.</p>
                </Reveal>
              )}
              {moreError && <span className="t-mono-sm text-text-dim">{EM_DASH} could not load older: {moreError}</span>}
            </div>
          </>
        )}
      </div>
    </Container>
  );
}

function VerifyResult({ result, verifying }: { result: ApiResult<ChainVerify> | null; verifying: boolean }) {
  if (verifying) return <span className="t-mono-sm text-text-muted">Re-reading every ledger row…</span>;
  if (!result) return <span className="t-mono-sm text-text-muted">Not verified in this session. Press Verify chain to re-check every link.</span>;
  if (!result.ok) {
    return (
      <span className="t-mono-sm text-text-muted">
        {EM_DASH} {result.offline ? "API offline, could not verify." : `Could not verify: ${result.error}`}
      </span>
    );
  }
  const v = result.data;
  if (v.valid) {
    return (
      <>
        <Chip tone="GREEN" mono>
          <span aria-hidden>●</span> CHAIN VALID
        </Chip>
        <span className="t-mono-sm text-text-muted">
          {v.entries ?? EM_DASH} entries · head {shortHash(v.head_hash)}
        </span>
      </>
    );
  }
  return (
    <>
      <Chip tone="RED" mono>
        <span aria-hidden>■</span> CHAIN BROKEN{v.broken_at_seq !== null ? ` at seq ${v.broken_at_seq}` : ""}
      </Chip>
      <span className="t-mono-sm text-text-muted">{v.reason ?? "no reason reported"}</span>
    </>
  );
}
