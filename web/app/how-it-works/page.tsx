import type { Metadata } from "next";
import { Trace } from "@/components/how/Trace";
import { Matrix } from "@/components/how/Matrix";
import { Chip } from "@/components/ui/Chip";
import { Reveal } from "@/components/ui/Reveal";
import { Container, Eyebrow, Section } from "@/components/ui/Section";
import { WordReveal } from "@/components/ui/WordReveal";
import { ADVISORY } from "@/lib/stations";

export const metadata: Metadata = { title: "How a verdict is made" };

export default function HowItWorksPage() {
  return (
    <>
      <Container className="pb-4 pt-16 sm:pt-24">
        <Eyebrow>Product</Eyebrow>
        <WordReveal as="h1" text="How a verdict is made" className="t-display-xl mt-3 font-display" />
        <p className="t-body-lg mt-6 max-w-[62ch] text-text-muted">
          Six steps run in order on every diff. Four of them ask Superlinked SIE models for a signal. Two are plain Python, and
          the last one makes the decision.
        </p>
      </Container>

      <Section variant="paper" labelledBy="trace-title" className="!pt-10">
        <Reveal rule>
          <h2 id="trace-title" className="t-headline font-display pb-6 pt-4">
            The six-row trace
          </h2>
        </Reveal>
        <Trace />
      </Section>

      <Section variant="ink" labelledBy="matrix-title">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
          <Reveal>
            <p className="t-label text-accent">Fail-closed matrix</p>
            <h2 id="matrix-title" className="t-display-lg mt-3 font-display">
              When a signal is missing, the answer is no.
            </h2>
            <p className="t-body-lg mt-5 max-w-[46ch] text-text-muted">
              Models return signals; Python enforces invariants. Any missing signal, unparsed guard output, or budget breach
              blocks the merge.
            </p>
          </Reveal>
          <Reveal rule delay={80}>
            <Matrix />
          </Reveal>
        </div>
      </Section>

      <Section variant="paper" labelledBy="why-title">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
          <Reveal>
            <p className="t-label text-accent">Design note</p>
            <h2 id="why-title" className="t-display-lg mt-3 font-display">
              Why SIE signals and not an LLM verdict
            </h2>
          </Reveal>
          <Reveal rule delay={80}>
            <div className="space-y-4">
              <p className="t-body-lg text-text-muted">
                A chat model that answers &ldquo;is this diff safe?&rdquo; gives a sentence. A sentence is hard to test, hard to
                replay, and easy to talk around.
              </p>
              <p className="t-body-lg text-text-muted">
                SIE models return structured signals instead: extracted spans, a guard label, similarity scores, rerank scores.
                Plain Python reads those signals under fixed rules. The same input and the same signals give the same verdict,
                and each verdict is written to a hash-chained ledger with an evidence ID.
              </p>
              <p className="t-body-lg text-text-muted">
                If a model is slow, missing, or returns something that cannot be parsed, the rules see a missing signal and
                block the merge.
              </p>
            </div>
          </Reveal>
        </div>
      </Section>

      <Section variant="surface" labelledBy="advisory-title">
        <Reveal rule>
          <p className="t-label pt-4 text-accent">Advisory only</p>
          <h2 id="advisory-title" className="t-headline mt-2 font-display">
            Two models talk but never decide
          </h2>
          <p className="t-body mt-3 max-w-[62ch] text-text-muted">
            These run beside the verdict path. Their output is labelled advisory in the cockpit and cannot change a verdict.
          </p>
        </Reveal>
        <ul className="m-0 mt-6 grid list-none gap-4 p-0 md:grid-cols-2">
          {ADVISORY.map((a, i) => (
            <li key={a.id}>
              <Reveal delay={i * 80} className="h-full border border-line bg-bg p-5">
                <p className="t-headline font-display">{a.name}</p>
                <p className="t-mono-sm mt-1 break-all text-text-muted">{a.model}</p>
                <div className="mt-3 flex gap-2">
                  <Chip tone="outline" mono>
                    SIE: {a.call}
                  </Chip>
                  <Chip tone="outline">not on the verdict path</Chip>
                </div>
              </Reveal>
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}
