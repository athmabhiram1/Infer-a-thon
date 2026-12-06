"use client";

import { useRef, useState, type DragEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { cn } from "@/lib/cn";
import { verifyBundleInput, type CheckResult } from "@/lib/verify";

type Outcome = (CheckResult & { kind: string }) | { pass: false; kind: "invalid-json"; reasons: string[] };
const MAX_BYTES = 2_000_000;

export function VerifyClient() {
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const input = useRef<HTMLInputElement>(null);

  async function loadFile(f: File | undefined) {
    if (!f) return;
    if (f.size > MAX_BYTES) {
      setOutcome({ pass: false, kind: "invalid-json", reasons: [`file is larger than ${MAX_BYTES / 1_000_000} MB`] });
      return;
    }
    setText(await f.text());
    setFileName(f.name);
    setOutcome(null);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    void loadFile(e.dataTransfer.files?.[0]);
  }

  async function run() {
    setBusy(true);
    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch (e) {
      setOutcome({ pass: false, kind: "invalid-json", reasons: [`not valid JSON: ${(e as Error).message}`] });
      setBusy(false);
      return;
    }
    try {
      setOutcome(await verifyBundleInput(parsed));
    } finally {
      setBusy(false);
    }
  }

  const notes = outcome?.reasons.filter((r) => r.startsWith("note:")) ?? [];
  const problems = outcome?.reasons.filter((r) => !r.startsWith("note:") && r !== "ok") ?? [];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:gap-16">
      <div>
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
          <p className="t-headline font-display">{over ? "Drop to load" : "Drop an evidence bundle here"}</p>
          <p className="t-body text-text-muted">A .json file. It is read in this browser and never uploaded.</p>
          <input
            ref={input}
            type="file"
            accept=".json,application/json"
            className="sr-only"
            aria-label="Choose an evidence bundle file"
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
          }}
          spellCheck={false}
          rows={12}
          placeholder='{"$schema": "batongate/v1", ...}'
          className="t-mono mt-2 w-full resize-y rounded-sm border border-line bg-bg p-3 text-text placeholder:text-text-dim focus:border-accent"
        />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button onClick={run} disabled={busy || text.trim() === ""}>
            {busy ? "Verifying\u2026" : "Verify"}
          </Button>
          {text && (
            <Button
              variant="ghost"
              onClick={() => {
                setText("");
                setFileName(null);
                setOutcome(null);
              }}
            >
              Clear
            </Button>
          )}
        </div>
      </div>

      <div className="lg:border-l lg:border-line lg:pl-12">
        <div aria-live="polite" className="min-h-[9rem]">
          {!outcome && (
            <div className="border border-line p-5">
              <p className="t-label text-text-muted">Result</p>
              <p className="t-body mt-2 text-text-muted">
                Nothing checked yet. Load a bundle and press Verify. The result is computed here from the file you give it.
              </p>
            </div>
          )}
          {outcome && (
            <div className="border border-line p-5" data-result={outcome.pass ? "pass" : "fail"}>
              <div className="flex flex-wrap items-center gap-3">
                <span
                  className={cn(
                    "t-headline inline-flex items-center rounded-sm border-2 px-3 py-1 font-display tracking-[0.08em]",
                    outcome.pass ? "border-green text-green" : "border-red text-red",
                  )}
                >
                  {outcome.pass ? "\u25CF PASS" : "\u25A0 FAIL"}
                </span>
                <Chip tone="outline" mono>
                  {outcome.kind}
                </Chip>
              </div>
              {problems.length > 0 && (
                <ul className="mt-4 list-none space-y-1 p-0">
                  {problems.map((r) => (
                    <li key={r} className="t-mono-sm text-text">
                      <span className="text-red">{"\u25A0"}</span> {r}
                    </li>
                  ))}
                </ul>
              )}
              {outcome.pass && problems.length === 0 && (
                <p className="t-body mt-4 text-text-muted">Every check that can run in the browser passed.</p>
              )}
              {notes.length > 0 && (
                <ul className="mt-4 list-none space-y-1 border-t border-line p-0 pt-3">
                  {notes.map((r) => (
                    <li key={r} className="t-mono-sm text-text-muted">
                      {r.replace(/^note:\s*/, "Not checked: ")}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <h2 className="t-headline mt-10 font-display">What is checked</h2>
        <p className="t-label mt-4 text-text-muted">Decision bundle (batongate/v1)</p>
        <ul className="t-body mt-2 list-disc space-y-1 pl-5 text-text-muted">
          <li>All 11 required keys are present, from $schema to signature.</li>
          <li>$schema is batongate/v1, decision_id is a non-empty string, reasons is a list.</li>
          <li>verdict is one of GREEN, YELLOW, RED, BLOCK, PARK, ALLOW.</li>
          <li>cost_usd is null or a non-negative number.</li>
          <li>payload_digest equals the SHA-256 of the canonical payload, so edits are detected.</li>
          <li>The signature envelope exists. An unsigned fallback is flagged, not passed off as signed.</li>
        </ul>
        <p className="t-label mt-5 text-text-muted">Run evidence (has run_id)</p>
        <ul className="t-body mt-2 list-disc space-y-1 pl-5 text-text-muted">
          <li>Required keys, the worm envelope, models and guards lists, and a non-negative integer warm_ms.</li>
          <li>The demo list covers GREEN, RED and SRE.</li>
          <li>The claimed verdict matches what its own fields imply.</li>
        </ul>
        <p className="t-label mt-5 text-text-muted">Not possible in a browser</p>
        <ul className="t-body mt-2 list-disc space-y-1 pl-5 text-text-muted">
          <li>Parent-bundle continuity and the ledger re-hash need files on disk. Use scripts/verify_chain.py for those.</li>
          <li>Values under secret-looking keys are never shown.</li>
        </ul>
      </div>
    </div>
  );
}
