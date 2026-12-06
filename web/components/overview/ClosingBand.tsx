import Link from "next/link";
import { Reveal } from "@/components/ui/Reveal";
import { Section } from "@/components/ui/Section";

export function ClosingBand() {
  return (
    <Section variant="surface" className="!py-14 sm:!py-16" labelledBy="closing-title">
      <Reveal className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
        <h2 id="closing-title" className="t-display-lg font-display">
          Inspect the live path
        </h2>
        <nav aria-label="Where to look" className="t-body-lg flex flex-wrap gap-x-8 gap-y-2 font-bold">
          <Link href="/cockpit" className="link-rule">Cockpit</Link>
          <Link href="/models" className="link-rule">SIE models</Link>
          <Link href="/verify" className="link-rule">Verify</Link>
        </nav>
      </Reveal>
    </Section>
  );
}
