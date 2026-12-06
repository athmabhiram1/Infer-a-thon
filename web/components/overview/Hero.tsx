import Link from "next/link";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Section";
import { VerdictStamp } from "@/components/ui/VerdictStamp";
import { WordReveal } from "@/components/ui/WordReveal";

export function Hero() {
  return (
    <section className="relative w-full pb-10 pt-14 sm:pt-20 lg:pt-24" aria-labelledby="hero-title">
      <Container>
        <div className="grid items-end gap-10 lg:grid-cols-[minmax(0,1fr)_auto] lg:gap-16">
          <div>
            <p className="t-label mb-6 text-accent">Pull-request assurance</p>
            <h1 id="hero-title" className="t-display-xl max-w-[17ch] font-display" style={{ ["--bar-delay" as string]: "1100ms" }}>
              <WordReveal text="A pull-request gate that" />{" "}
              <span className="accent-bar font-display italic">
                <WordReveal text="shows its work." startIndex={5} />
              </span>
            </h1>
            <p className="t-body-lg mt-8 max-w-[56ch] text-text-muted">
              BatonGate asks Superlinked SIE models for signals and lets deterministic code decide. If a signal is missing, it fails closed.
            </p>
            <div className="mt-8 flex flex-wrap gap-4">
              <ButtonLink href="/cockpit">Open the cockpit</ButtonLink>
              <ButtonLink href="/how-it-works" variant="secondary">
                See how a verdict is made
              </ButtonLink>
            </div>
            <p className="t-mono-sm mt-4 text-text-muted">
              <Link href="/cockpit" className="underline underline-offset-4 hover:text-text">
                Paste any public GitHub PR link in the cockpit.
              </Link>
            </p>
          </div>
          <div className="hidden pb-2 lg:flex lg:flex-col lg:items-center lg:gap-5 lg:pr-4">
            <VerdictStamp verdict="RED" size="xl" rotate={-6} label="FAIL-CLOSED" shadow />
            <p className="t-mono-sm text-text-dim">illustrative</p>
          </div>
        </div>
      </Container>
    </section>
  );
}
