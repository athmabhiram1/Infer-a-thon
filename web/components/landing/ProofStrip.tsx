/* Static receipt cards. Hashes/numbers are ILLUSTRATIVE placeholders —
   the live values live in logs/ledger.jsonl + the evidence pack. */

const RECEIPTS = [
  {
    tag: "Receipt 01 · WORM ledger",
    title: "Append-only, hash-chained",
    body: "Every gate writes JSONL with matching IDs, latency, and cost. Files open O_APPEND and lock read-only — history can be verified, never rewritten.",
    hash: (
      <>
        <b>chain</b> sha256:9f2c…a41e · <b>verify</b> scripts/verify_chain.py
        <br />
        <b>seal</b> chmod 444 · O_APPEND
      </>
    ),
  },
  {
    tag: "Receipt 02 · Metering",
    title: "Exact cost, not claimed cost",
    body: "Spend is read from served_by / upstream / fallback_reason plus raw headers, then reconciled nightly against the console CSV. Missing data reads as missing — never zero.",
    hash: (
      <>
        <b>sample</b> $0.0041 · tokens × price
        <br />
        <b>reconcile</b> served_by=dedicated|relay
      </>
    ),
  },
  {
    tag: "Receipt 03 · Evals",
    title: "20 golden PR traps",
    body: "A frozen corpus of synthetic replay traps guards the gate against regressions and memorized answers. Contaminated inputs BLOCK and pin their eval ID.",
    hash: (
      <>
        <b>corpus</b> evals/golden/lane1_golden.jsonl
        <br />
        <b>rule</b> cosine &gt; 0.92 → contaminated
      </>
    ),
  },
];

export default function ProofStrip() {
  return (
    <section className="section proof" id="proof">
      <div className="wrap">
        <div className="section-head">
          <p className="kicker">
            <span className="rule" aria-hidden="true" />
            Proof, not promises
          </p>
          <h2>Every claim stapled to a receipt.</h2>
          <p className="lede">
            Judges don&apos;t take vibes. Each of these artifacts exists in the
            repo today — static samples below, live values in the cockpit.
          </p>
        </div>
        <div className="proof-grid">
          {RECEIPTS.map((r) => (
            <article key={r.tag} className="card receipt">
              <p className="receipt-tag">{r.tag}</p>
              <h3>{r.title}</h3>
              <p>{r.body}</p>
              <p className="receipt-hash">{r.hash}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
