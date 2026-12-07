"use client";

import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { cn } from "@/lib/cn";
import { EM_DASH } from "@/lib/verdict";
import { verifyBundleInput, type CheckResult } from "@/lib/verify";
import {
  isDecisionBundle,
  loadBundle,
  loadLatestBundle,
  loadRunEvidence,
  parseInput,
  postVerify,
  recentDecisions,
  tamper,
  type ApiCheck,
  type ApiVerify,
  type CheckStatus,
  type LoadResult,
} from "@/lib/verifyApi";
import type { Decision } from "@/components/ledger/ledgerApi";

type Outcome =
  | { t: "parse"; message: string }
  | { t: "api"; data: ApiVerify; unsigned: boolean }
  | { t: "local"; why: string; local: CheckResult & { kind: string } }
  | { t: "message"; title: string; message: string };

const MAX_BYTES = 2_000_000;
const MARK: Record<CheckStatus, { glyph: string; cls: string; word: string }> = {
  pass: { glyph: "\u25CF", cls: "text-green-ink", word: "pass" },
  fail: { glyph: "\u25A0", cls: "text-red-ink", word: "fail" },
  warn: { glyph: "\u25B2", cls: "text-yellow-ink", word: "warn" },
  skip: { glyph: "\u25CB", cls: "text-text-dim", word: "skipped" },
};

function CheckRow({ c }: { c: ApiCheck }) {
  const m = MARK[c.status];
  return (
    <li className="border-t border-line first:border-t-0" data-check={c.id} data-status={c.status}>
      <details open={c.status === "fail"} className="group">
        <summary className="t-mono-sm flex cursor-pointer list-none items-start gap-2 py-2 [&::-webkit-details-marker]:hidden">
          <span className={cn("shrink-0", m.cls)} aria-hidden="true">
            {m.glyph}
          </span>
          <span className="sr-only">{m.word}: </span>
          <span className="min-w-0 flex-1 text-text">{c.label}</span>
          <span className="shrink-0 text-text-dim group-open:rotate-90" aria-hidden="true">
            {c.detail ? "\u203A" : ""}
          </span>
        </summary>
        {c.detail && <p className="t-mono-sm m-0 pb-3 pl-6 text-text-muted [overflow-wrap:anywhere]">{c.detail}</p>}
      </details>
    </li>
  );
}

export function VerifyClient() {
  const params = useSearchParams();
  const deepId = params.get("id");
  const deepRun = params.get("run");
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState<string | null>(null);
  const [sourceNote, setSourceNote] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [recent, setRecent] = useState<{ state: "loading" | "ok" | "offline"; items: Decision[] }>({ state: "loading", items: [] });
  const [pick, setPick] = useState("");
  const [tamperNote, setTamperNote] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const deepDone = useRef(false);

  useEffect(() => {
    let live = true;
    void recentDecisions(10).then((r) => {
      if (live) setRecent(r.ok ? { state: "ok", items: r.items } : { state: "offline", items: [] });
    });
    return () => {
      live = false;
    };
  }, []);

  const verifyText = useCallback(async (raw: string) => {
    setBusy(true);
    setOutcome(null);
    try {
      const p = parseInput(raw);
      if (!p.ok) {
        setOutcome({ t: "parse", message: p.message });
        return;
      }
      const res = await postVerify(p.value);
      if (res.ok) {
        const sig = p.value.signature;
        const unsigned = !!sig && typeof sig === "object" && (sig as Record<string, unknown>).unsigned === true;
        setOutcome({ t: "api", data: res.data, unsigned });
        return;
      }
      if (res.reason === "rate-limit") return setOutcome({ t: "message", title: "Rate limited", message: res.message });
      if (res.reason === "too-large") return setOutcome({ t: "message", title: "Input too large", message: res.message });
      if (res.reason === "bad-json") return setOutcome({ t: "message", title: "Invalid JSON", message: res.message });
      const local = await verifyBundleInput(p.value);
      setOutcome({ t: "local", why: res.reason === "offline" ? "API offline" : "API error", local });
    } finally {
      setBusy(false);
    }
  }, []);

  const applyLoad = useCallback(
    async (r: LoadResult, autoVerify: boolean) => {
      if (!r.ok) {
        setOutcome({ t: "message", title: "Could not load", message: r.message });
        return;
      }
      setText(r.json);
      setFileName(null);
      setTamperNote(null);
      setSourceNote(`Loaded from ${r.source}`);
      if (autoVerify) await verifyText(r.json);
      else setOutcome(null);
    },
    [verifyText],
  );

  useEffect(() => {
    if (deepDone.current) return;
    if (deepId) {
      deepDone.current = true;
      void loadBundle(deepId).then((r) => applyLoad(r, true));
    } else if (deepRun === "1") {
      deepDone.current = true;
      void loadRunEvidence().then((r) => applyLoad(r, true));
    }
  }, [deepId, deepRun, applyLoad]);

  async function loadFile(f: File | undefined) {
    if (!f) return;
    if (f.size > MAX_BYTES) {
      setOutcome({ t: "message", title: "File too large", message: `The file is larger than ${MAX_BYTES / 1_000_000} MB.` });
      return;
    }
    setText(await f.text());
    setFileName(f.name);
    setSourceNote(null);
    setTamperNote(null);
    setOutcome(null);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    void loadFile(e.dataTransfer.files?.[0]);
  }

  function download() {
    const p = parseInput(text);
    const body = p.ok ? JSON.stringify(p.value, null, 2) : text;
    const url = URL.createObjectURL(new Blob([body], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName ?? "batongate-evidence.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function doTamper() {
    const t = tamper(text);
    if (!t) return;
    setText(t.text);
    setTamperNote(t.note);
    setOutcome(null);
  }

  const latestDisabled = recent.state !== "ok" || recent.items.length === 0;
  const latestWhy = recent.state === "offline" ? `${EM_DASH} API offline` : recent.state === "ok" && recent.items.length === 0 ? `${EM_DASH} ledger is empty` : null;
  const canTamper = isDecisionBundle(text);

  const checks = outcome?.t === "api" ? outcome.data.checks : [];
  const hasSignWarn = checks.some((c) => c.status === "warn" && /sign/i.test(`${c.id} ${c.label}`));

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:gap-16">
      <div>
        <section aria-labelledby="live-load" className="mb-8 border border-line p-4">
          <h2 id="live-load" className="t-label text-text-muted">
            Load from the live system
          </h2>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button
              variant="secondary"
              size="sm"
              disabled={latestDisabled || busy}
              onClick={async () => applyLoad(await loadLatestBundle(), false)}
            >
              Latest decision bundle
            </Button>
            <Button variant="secondary" size="sm" disabled={busy} onClick={async () => applyLoad(await loadRunEvidence(), false)}>
              Run evidence
            </Button>
            <label className="sr-only" htmlFor="pick-decision">
              Pick a decision
            </label>
            <select
              id="pick-decision"
              value={pick}
              disabled={latestDisabled || busy}
              onChange={async (e) => {
                const id = e.target.value;
                setPick(id);
                if (id) await applyLoad(await loadBundle(id), false);
              }}
              className="t-mono-sm h-9 max-w-full rounded-sm border border-line bg-bg px-2 text-text focus:border-accent disabled:opacity-50"
            >
              <option value="">Pick a decision</option>
              {recent.items.map((d) => (
                <option key={d.evidence_id} value={d.evidence_id}>
                  {d.evidence_id} {"\u00B7"} {d.verdict ?? EM_DASH}
                </option>
              ))}
            </select>
          </div>
          {latestWhy && <p className="t-mono-sm mt-2 text-text-muted">{latestWhy}</p>}
        </section>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
          data-state={over ? "drag-over" : "idle"}
          className={cn(
            "flex flex-col items-start gap-3 border-2 border-dashed px-5 py-8 transition-colors duration-150 sm:items-center sm:text-center",
            over ? "border-accent bg-accent-wash" : "border-line bg-surface",
          )}
        >
          <p className="t-headline font-display">{over ? "Drop to load" : "Drop an evidence file here"}</p>
          <p className="t-body text-text-muted">A .json file. It is read in this browser, then sent to this API only when you press Verify.</p>
          <input
            ref={input}
            type="file"
            accept=".json,application/json"
            className="sr-only"
            aria-label="Choose an evidence file"
            data-testid="file-input"
            onChange={(e) => {
              void loadFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <Button variant="secondary" onClick={() => input.current?.click()}>
            Choose file
          </Button>
          {fileName && <p className="t-mono-sm text-text-muted">Loaded: {fileName}</p>}
        </div>

        <label htmlFor="bundle-text" className="t-label mt-6 block text-text-muted">
          Or paste the JSON
        </label>
        <textarea
          id="bundle-text"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setOutcome(null);
            setSourceNote(null);
            setTamperNote(null);
          }}
          spellCheck={false}
          rows={12}
          placeholder='{"$schema": "batonGate/v1", ...}'
          className="t-mono mt-2 w-full resize-y rounded-sm border border-line bg-bg p-3 text-text placeholder:text-text-dim focus:border-accent"
        />
        {sourceNote && (
          <p className="t-mono-sm mt-2 text-text-muted" data-testid="source-note">
            {sourceNote}
          </p>
        )}
        {tamperNote && (
          <p className="t-mono-sm mt-1 text-text" data-testid="tamper-note">
            Edited in this box: {tamperNote}. Press Verify to see it fail.
          </p>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button onClick={() => void verifyText(text)} disabled={busy || text.trim() === ""}>
            {busy ? "Verifying\u2026" : "Verify"}
          </Button>
          <Button variant="secondary" disabled={text.trim() === ""} onClick={download}>
            Download .json
          </Button>
          {text && (
            <Button
              variant="ghost"
              onClick={() => {
                setText("");
                setFileName(null);
                setSourceNote(null);
                setTamperNote(null);
                setOutcome(null);
              }}
            >
              Clear
            </Button>
          )}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Button variant="ghost" size="sm" disabled={!canTamper || busy} onClick={doTamper}>
            Tamper with it
          </Button>
          <span className="t-mono-sm text-text-muted">demo only: modifies the JSON in this box, not the ledger</span>
        </div>
      </div>

      <div className="lg:border-l lg:border-line lg:pl-12">
        <div aria-live="polite" className="min-h-[9rem]" data-testid="result-region">
          {!outcome && (
            <div className="border border-line p-5">
              <p className="t-label text-text-muted">Result</p>
              <p className="t-body mt-2 text-text-muted">
                Nothing checked yet. Load a bundle from the live system or paste one, then press Verify. The API checks it against its ledger.
              </p>
            </div>
          )}

          {outcome?.t === "parse" && (
            <div className="border border-line p-5" data-result="input-error" role="alert">
              <p className="t-label text-text-muted">Input problem</p>
              <p className="t-body mt-2 text-text [overflow-wrap:anywhere]">{outcome.message}</p>
            </div>
          )}

          {outcome?.t === "message" && (
            <div className="border border-line p-5" data-result="message" role="alert">
              <p className="t-label text-text-muted">{outcome.title}</p>
              <p className="t-body mt-2 text-text">{outcome.message}</p>
              <p className="t-mono-sm mt-2 text-text-muted">Nothing was verified.</p>
            </div>
          )}

          {outcome?.t === "api" && (
            <div className="border border-line p-5" data-result={outcome.data.pass ? "pass" : "fail"}>
              <div className="flex flex-wrap items-center gap-3">
                <span
                  className={cn(
                    "t-headline inline-flex items-center rounded-sm border-2 px-3 py-1 font-display tracking-[0.08em]",
                    outcome.data.pass ? "border-green text-green-ink" : "border-red text-red-ink",
                  )}
                >
                  {outcome.data.pass ? "\u25CF PASS" : "\u25A0 FAIL"}
                </span>
                <Chip tone="outline" mono>
                  {outcome.data.kind}
                </Chip>
              </div>
              {outcome.data.summary && <p className="t-body mt-3 text-text-muted">{outcome.data.summary}</p>}
              {checks.length > 0 && (
                <ul className="m-0 mt-4 list-none border border-line px-3 py-0" data-testid="checks">
                  {checks.map((c) => (
                    <CheckRow key={c.id} c={c} />
                  ))}
                </ul>
              )}
              {outcome.unsigned && !hasSignWarn && (
                <p className="t-mono-sm mt-3 text-text-muted">
                  {"\u25B2"} Unsigned bundle. The ledger on this API is the trust root, not a signature.
                </p>
              )}
              {outcome.data.verified_against === "ledger" && (
                <p className="t-mono-sm mt-4 border-t border-line pt-3 text-text-muted" data-testid="ledger-line">
                  Verified against the live ledger on this API
                </p>
              )}
            </div>
          )}

          {outcome?.t === "local" && (
            <div className="border border-line p-5" data-result="not-verified">
              <div className="flex flex-wrap items-center gap-3">
                <span className="t-headline inline-flex items-center rounded-sm border-2 border-dashed border-text-dim px-3 py-1 font-display tracking-[0.08em] text-text-muted">
                  {"\u25CC"} NOT VERIFIED
                </span>
                <Chip tone="outline" mono>
                  {outcome.local.kind}
                </Chip>
              </div>
              <p className="t-body mt-3 text-text">
                NOT VERIFIED {"\u2014"} {outcome.why}. Structure only: {outcome.local.pass ? "looks well-formed" : "has problems"}.
              </p>
              <p className="t-mono-sm mt-1 text-text-muted">
                Without the ledger, a forged file can look well-formed. This is not a pass.
              </p>
              <ul className="m-0 mt-4 list-none space-y-1 p-0">
                {outcome.local.reasons
                  .filter((r) => r !== "ok")
                  .map((r) => (
                    <li key={r} className="t-mono-sm text-text-muted">
                      {r.startsWith("note:") ? r.replace(/^note:\s*/, "Not checked: ") : `\u25A0 ${r}`}
                    </li>
                  ))}
              </ul>
            </div>
          )}
        </div>

        <h2 className="t-headline mt-10 font-display">What is checked</h2>
        <p className="t-body mt-2 text-text-muted">The API checks the file against its own ledger. Nothing is trusted from the file alone.</p>
        <ul className="t-body mt-2 list-disc space-y-1 pl-5 text-text-muted">
          <li>Digest recompute: payload_digest must equal the SHA-256 of the canonical payload.</li>
          <li>Ledger lookup: the decision must exist in the ledger by evidence id.</li>
          <li>Field match: verdict, reasons, input hash and the rest must match the ledger entry.</li>
          <li>Chain validity: the ledger hash chain must verify end to end.</li>
          <li>Parent link: parent_evidence_id must point to an earlier ledger entry.</li>
          <li>Run evidence: the claimed worm head hash must match the live ledger head.</li>
        </ul>
        <p className="t-label mt-5 text-text-muted">Not possible</p>
        <ul className="t-body mt-2 list-disc space-y-1 pl-5 text-text-muted">
          <li>The trust root is the ledger on this API. If you do not trust that server, this result proves nothing to you.</li>
          <li>An unsigned fallback is flagged. cosign signing is not enabled unless the bundle says it is signed.</li>
          <li>If the API is offline, only a structure check runs. That is shown as NOT VERIFIED, never PASS.</li>
        </ul>
      </div>
    </div>
  );
}
