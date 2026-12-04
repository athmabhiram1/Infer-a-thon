/* M1→M4 staged pipeline — pure CSS grid, no images. Stacks on mobile. */

const STAGES = [
  {
    id: "M1 · Triage",
    title: "TriageRouter",
    body: "AST blast-radius maps what the diff touches; SIE retrieval surfaces five similar past fixes as an advisory hint.",
    edge: "Edge: unknown blast-radius → fail closed",
  },
  {
    id: "M2 · Freeze",
    title: "EvalFreezer + LeakScan",
    body: "Secrets regex freezes on hit; similarity over 0.92 or a verbatim test string marks the input contaminated and pins the eval ID.",
    edge: "Edge: contaminated → BLOCK",
  },
  {
    id: "M3 · Money + veto",
    title: "CostLedger + SafetyGate",
    body: "Tokens × price lands in the ledger while deterministic vetoes (injection, homoglyph, budget) run. No LLM in the chain.",
    edge: "Edge: over budget → BLOCK",
  },
  {
    id: "M4 · Proof",
    title: "ReadinessProbe + Pack",
    body: "Coherence probe plus the typed decide signal feed one deterministic score — then the verdict packs {verdict, why, tests, owner, evidence_id}.",
    edge: "Edge: not loaded → YELLOW + Retry-After",
  },
];

export default function HowItWorks() {
  return (
    <section className="section" id="how">
      <div className="wrap">
        <div className="section-head">
          <p className="kicker">
            <span className="rule" aria-hidden="true" />
            How it works
          </p>
          <h2>Four stages. One verdict. Zero hand-waving.</h2>
          <p className="lede">
            A pull request walks the pipeline left to right. Any stage can
            stop the line — and every stop writes its reason to the ledger.
          </p>
        </div>
        <ol className="pipeline">
          {STAGES.map((s) => (
            <li key={s.id} className="stage">
              <span className="stage-id">{s.id}</span>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
              <p className="stage-edge">{s.edge}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
