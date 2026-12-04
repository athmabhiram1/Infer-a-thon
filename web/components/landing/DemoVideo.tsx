/* Demo-video placeholder: 16:9 card + the real 90-sec beat sheet
   from docs/DEMO-SCRIPT.md so the page is demo-ready before footage lands. */

const BEATS = [
  ["0:00 – 0:15", "Run demo/90sec.sh on the clean candidate. Read the returned verdict — never preannounce GREEN."],
  ["0:15 – 0:35", "Auth-guard exercise: the empty-Bearer flaw and its guard, scoped to the sibling helpers the fixture actually covers."],
  ["0:35 – 0:55", "Coverage exercise with sandbox test output and re-gate evidence — a YELLOW-to-GREEN remediation you can watch."],
  ["0:55 – 1:15", "SRE dry-run only when live: API route, authenticated reviewer receipt, linked WORM entries. Otherwise the beat is skipped, out loud."],
  ["1:15 – 1:30", "Debug endpoint plus make verify. Costs, routing, readiness, and hashes read from live output — missing fields stay unknown."],
];

export default function DemoVideo() {
  return (
    <section className="section" id="demo" style={{ background: "var(--paper-deep)", borderBlock: "1px solid var(--hairline-strong)" }}>
      <div className="wrap">
        <div className="section-head">
          <p className="kicker">
            <span className="rule" aria-hidden="true" />
            90-second demo
          </p>
          <h2>One command. Ninety seconds. Receipts.</h2>
          <p className="lede">
            The runner prints what the API returned — labeled, unscripted —
            and exits 2 with a recording location if the service is down.
          </p>
        </div>
        <div className="demo-grid">
          <a
            className="video-shell"
            href="#demo"
            aria-label="Demo video placeholder — recorded run drops here"
          >
            <span className="video-play" aria-hidden="true">
              ▶
            </span>
            <span className="video-title">90-sec run · footage lands here</span>
            <span className="video-sub mono">
              demo/90sec.sh — keep the URL bar visible, read the JSON the API
              returns
            </span>
          </a>
          <ol className="beats">
            {BEATS.map(([t, d]) => (
              <li key={t}>
                <span className="beat-t">{t}</span>
                <span className="beat-d">{d}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
