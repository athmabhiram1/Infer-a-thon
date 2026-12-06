import Link from "next/link";
import { Reveal } from "@/components/ui/Reveal";
import { Section } from "@/components/ui/Section";

function Flow({ steps }: { steps: readonly string[] }) {
  return (
    <ol className="t-mono-sm m-0 flex list-none flex-wrap items-center gap-y-2 p-0 text-text">
      {steps.map((s, i) => (
        <li key={s} className="flex items-center">
          <span className="rounded-sm border border-line px-2.5 py-1.5">{s}</span>
          {i < steps.length - 1 && <span aria-hidden className="mx-1 h-px w-4 bg-text-dim sm:w-6" />}
        </li>
      ))}
    </ol>
  );
}

function Lane({ eyebrow, title, steps, text, href, cta }: { eyebrow: string; title: string; steps: readonly string[]; text: string; href: string; cta: string }) {
  return (
    <div>
      <p className="t-label text-accent">{eyebrow}</p>
      <h3 className="t-headline mt-2">{title}</h3>
      <div className="mt-6">
        <Flow steps={steps} />
      </div>
      <p className="t-body-lg mt-6 max-w-[46ch] text-text-muted">{text}</p>
      <Link href={href} className="link-rule t-body mt-5 inline-block font-bold">
        {cta} {"\u2192"}
      </Link>
    </div>
  );
}

export function TwoLanes() {
  return (
    <Section variant="paper" labelledBy="lanes-title">
      <Reveal rule>
        <h2 id="lanes-title" className="t-display-lg font-display">
          Two lanes
        </h2>
      </Reveal>
      <Reveal className="mt-10 grid gap-12 md:grid-cols-2 md:gap-0" delay={100}>
        <div className="md:pr-12 lg:pr-16">
          <Lane
            eyebrow="PR gate"
            title="Score a diff"
            steps={["diff", "SIE signals", "Python rules", "verdict"]}
            text="Scores unified diffs with four SIE models on the verdict path and writes a hash-chained receipt."
            href="/cockpit"
            cta="Open Cockpit"
          />
        </div>
        <div className="border-t border-line pt-12 md:border-l md:border-t-0 md:pl-12 md:pt-0 lg:pl-16">
          <Lane
            eyebrow="SRE webhook check"
            title="Catch dangling webhooks"
            steps={["webhook YAML", "missing Service", "120s approval", "re-gate"]}
            text="Finds admission webhooks that point at a Service with no backend, proposes a dry-run fix, and re-gates only after a human approves within 120 seconds."
            href="/sre"
            cta="Open SRE lane"
          />
        </div>
      </Reveal>
    </Section>
  );
}
