/* Two lanes, one engine (ARCHITECTURE.md v3 — locked). */

export default function Architecture() {
  return (
    <section className="section" id="lanes">
      <div className="wrap">
        <div className="section-head">
          <p className="kicker">
            <span className="rule" aria-hidden="true" />
            Architecture
          </p>
          <h2>Two lanes. One engine.</h2>
          <p className="lede">
            Both lanes are main features — nothing removed, one shared
            verifier, one evidence format, one sandbox.
          </p>
        </div>
        <div className="lanes">
          <article className="lane lane-primary">
            <p className="lane-flag">Lane 1 · Primary</p>
            <h3>The PR gate</h3>
            <p>
              Every pull request is triaged, frozen, metered, and packed
              before it may merge. The line you watched in the hero.
            </p>
            <p className="lane-flow">
              diff → <b>AST blast-radius</b> → SIE votes →{" "}
              <b>deterministic verdict</b> → evidence pack
            </p>
          </article>
          <article className="lane lane-co">
            <p className="lane-flag">Lane 2 · Co-main</p>
            <h3>The absent cause</h3>
            <p>
              Webhook YAML joined against the service inventory catches
              dangling references — then dry-runs the fix and waits for a
              human approval before re-gating.
            </p>
            <p className="lane-flow">
              webhook YAML + inventory → <b>dangling check</b> → RED/YELLOW
              verdict → dry-run fix → <b>human approval</b> → re-gate
            </p>
          </article>
        </div>
        <div className="engine-bar">
          <p className="engine-label">Shared engine · both lanes</p>
          <p className="engine-flow">
            <b>policy.evaluate</b> (fail-closed) → <b>worm.append</b> ledger →{" "}
            <b>evidence.pack</b> → remediate loop (sandbox + pytest + re-gate)
            → verify (manifest + chain + metering + eval)
          </p>
        </div>
      </div>
    </section>
  );
}
