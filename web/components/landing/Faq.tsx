/* Judging-trap FAQ — answers grounded in docs/DEMO-SCRIPT.md +
   docs/RUBRIC-MAP.md. Native <details>: no JS, offline-safe. */

const ITEMS = [
  {
    q: "Does the LLM decide the verdict?",
    a: "No. The decision source is deterministic policy code — the veto chain in src/guard/policy.py over locked thresholds. A model may narrate the outcome for humans, and only an evidence record substantiates any particular run. Never attribute a verdict to narration.",
  },
  {
    q: "What happens when something is unknown?",
    a: "The gate fails closed. Missing readiness, missing ledger fields, and unverified upstream claims stay visibly unknown — they are never rendered as zero, never smoothed over, and never quietly passed. The deny path logs RED.",
  },
  {
    q: "Where do the cost numbers come from?",
    a: "From the ledger, not the slideware. Metering reads served_by / upstream / fallback_reason (plus raw-header fallback for streams) and appends exact tokens × price rows to logs/ledger.jsonl, reconciled nightly against the console CSV. If a number isn't on the visible record, it's illustrative.",
  },
  {
    q: "What's synthetic and what's verified?",
    a: "Local replay payloads are synthetic injected exercises — they test the harness path, not upstream behavior. The verified boundary is narrow and written down: e.g. discussion #15192 documented the empty-Bearer flaw in sibling helpers and #15220 guarded those siblings; whether the #11560 helper has the guard is unverified. We demo exactly that, nothing more.",
  },
  {
    q: "What if the live API is down during the demo?",
    a: "The runner exits 2 and prints a labeled recording location — and the narrator says so out loud: the live API is unavailable, switching to the labeled recording. No simulated approvals, no fabricated re-gate successes, ever.",
  },
];

export default function Faq() {
  return (
    <section className="section" id="faq">
      <div className="wrap">
        <div className="section-head">
          <p className="kicker">
            <span className="rule" aria-hidden="true" />
            Judging traps, answered
          </p>
          <h2>Ask the hard questions first.</h2>
        </div>
        <div className="faq-list">
          {ITEMS.map((item) => (
            <details key={item.q} className="faq-item">
              <summary>{item.q}</summary>
              <p className="faq-body">{item.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
