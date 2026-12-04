import Link from "next/link";

export default function FooterCta() {
  return (
    <>
      <section className="footer-cta" id="gate">
        <div className="wrap footer-cta-inner">
          <p className="kicker" style={{ color: "#ffe9e1" }}>
            <span
              className="rule"
              aria-hidden="true"
              style={{ background: "#ffe9e1" }}
            />
            Ready when your queue is
          </p>
          <h2>Gate your next PR in ninety seconds.</h2>
          <p>
            Watch the cockpit read a live verdict — or run the script
            yourself. Every number on screen traces back to a ledger row.
          </p>
          <div className="hero-ctas" style={{ justifyContent: "center" }}>
            <Link href="/cockpit" className="btn btn-ghost">
              Try the live gate →
            </Link>
            <a href="#demo" className="btn btn-ghost">
              Rehearse the demo
            </a>
          </div>
        </div>
      </section>
      <footer className="colophon">
        <div className="wrap colophon-inner">
          <span>
            BatonGate · SIE senses, Python decides · samples labeled, live
            claims from the ledger
          </span>
          <span>
            <a href="#proof">Proof</a> · <a href="#how">Pipeline</a> ·{" "}
            <a href="#faq">FAQ</a>
          </span>
        </div>
      </footer>
    </>
  );
}
