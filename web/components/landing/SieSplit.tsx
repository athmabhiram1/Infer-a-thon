/* The core split: SIE senses (advisory), deterministic Python decides. */

const SENSES = [
  <>
    <code>client.encode(&quot;BAAI/bge-m3&quot;, diff)</code> retrieves five
    similar past fixes from LanceDB / SQLite.
  </>,
  <>
    Rerank hint is <em>advisory only</em> until exemplars pass n ≥ 300.
  </>,
  <>
    Coherence probe plus typed <code>merge-ready?</code> signal via the decide
    model on <code>/v1/decisions</code> — advisory, never decisive.
  </>,
  <>Model IDs are pinned in the registry; an unlisted model never runs.</>,
];

const DECIDES = [
  <>
    Veto chain in order: NFKC normalize → secrets → injection → SIE vote →
    budget. First hit wins, and it wins RED.
  </>,
  <>
    Thresholds ship locked in <code>policies/thresholds.lock.json</code> —
    policy-as-config, calibrated, reviewable.
  </>,
  <>
    Unknown state fails <em>closed</em>: missing readiness, missing ledger
    fields, and unverified claims stay unknown, never zero.
  </>,
  <>
    The remediate loop (sandbox → pytest 60s → re-gate) can earn GREEN; the
    deny path stays RED.
  </>,
];

export default function SieSplit() {
  return (
    <section className="section split" id="senses">
      <div className="wrap">
        <div className="section-head">
          <p className="kicker">
            <span className="rule" aria-hidden="true" />
            SIE + sensors / Python decides
          </p>
          <h2>Small models look. Python rules.</h2>
          <p className="lede" style={{ color: "#b7ae9f" }}>
            Superlinked Inference Engine supplies the senses — embeddings,
            retrieval, advisory scores. The verdict itself is computed by
            boring, auditable, deterministic code.
          </p>
        </div>
        <div className="split-grid">
          <div className="split-pane senses">
            <h3>SIE senses</h3>
            <p className="pane-sub">Advisory · measured · pinned</p>
            <ul className="split-list">
              {SENSES.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </div>
          <div className="split-pane decides">
            <h3>Python decides</h3>
            <p className="pane-sub">Deterministic · fail-closed</p>
            <ul className="split-list">
              {DECIDES.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
        <p className="split-rule">
          The LLM may narrate the verdict. <em>Python casts it.</em>
        </p>
      </div>
    </section>
  );
}
