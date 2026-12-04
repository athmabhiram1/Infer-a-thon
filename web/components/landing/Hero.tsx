import Link from "next/link";

/* Three static sample verdict cards. Copy is ILLUSTRATIVE — live verdicts
   come only from the running API + ledger, never from this page. */
const SAMPLES = [
  {
    name: "fastapi · clean candidate",
    pill: "pill pill-ship",
    verdict: "SHIP",
    lines: [
      ["route", "encode→rerank→plan"],
      ["guard", "pass · no secrets"],
      ["cost", "$0.0041 · ledger #11821"],
    ],
  },
  {
    name: "auth-guard · empty Bearer",
    pill: "pill pill-fix",
    verdict: "FIX",
    lines: [
      ["route", "sibling-helper flaw"],
      ["guard", "empty-token veto"],
      ["next", "sandbox → pytest → re-gate"],
    ],
  },
  {
    name: "cart_total · leaked key",
    pill: "pill pill-block",
    verdict: "BLOCK",
    lines: [
      ["freeze", "secret regex hit"],
      ["leak", "contaminated · pinned"],
      ["deny", "fail-closed · RED logged"],
    ],
  },
];

export default function Hero() {
  return (
    <section className="hero">
      <div className="wrap hero-grid">
        <div>
          <p className="hero-time reveal">2:47 AM · merge queue on fire</p>
          <h1 className="reveal" style={{ ["--d" as string]: "60ms" }}>
            Who decides what <span className="hook-red">ships</span> while you
            sleep?
          </h1>
          <p className="lede reveal" style={{ ["--d" as string]: "120ms" }}>
            <strong>BatonGate gates every pull request in about 90 seconds.</strong>{" "}
            Sensors sense, deterministic Python policy decides, and each
            verdict ships with a signed evidence pack. An LLM may narrate the
            result — <strong>it never decides it</strong>.
          </p>
          <div
            className="hero-ctas reveal"
            style={{ ["--d" as string]: "180ms" }}
          >
            <Link href="/cockpit" className="btn btn-primary">
              Try the live gate →
            </Link>
            <a href="#demo" className="btn btn-ghost">
              Watch the 90-sec demo
            </a>
          </div>
          <p className="hero-note reveal" style={{ ["--d" as string]: "240ms" }}>
            Live claims come only from the running API and its ledger. The
            three cards are labeled samples of the verdict line.
          </p>
        </div>

        <div
          className="verdict-line reveal"
          style={{ ["--d" as string]: "200ms" }}
          role="img"
          aria-label="Sample 90-second verdict line: one SHIP, one FIX, one BLOCK card"
        >
          <div className="verdict-line-head">
            <span>
              <span className="live-dot" aria-hidden="true" />
              90-sec verdict line · sample
            </span>
            <span>~90s</span>
          </div>
          <div className="verdict-cards">
            {SAMPLES.map((s) => (
              <article key={s.name} className="verdict-card">
                <div className="verdict-card-top">
                  <span className="verdict-card-name">{s.name}</span>
                  <span className={s.pill}>
                    <span className="dot" aria-hidden="true" />
                    {s.verdict}
                  </span>
                </div>
                <p className="verdict-card-receipt">
                  {s.lines.map(([k, v]) => (
                    <span key={k}>
                      <b>{k}</b> {v}
                      <br />
                    </span>
                  ))}
                </p>
              </article>
            ))}
          </div>
          <div className="verdict-line-foot">
            Illustrative sample — not a live API result
          </div>
        </div>
      </div>
    </section>
  );
}
