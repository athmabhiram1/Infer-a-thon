import type { Metadata } from "next";
import { ButtonLink } from "@/components/ui/Button";
import { Container, Eyebrow } from "@/components/ui/Section";

const LINKS = [
  ["Cockpit", "/cockpit"],
  ["SRE lane", "/sre"],
  ["Ledger", "/ledger"],
  ["How it works", "/how-it-works"],
] as const;

export const metadata: Metadata = { title: "Page not found" };
export default function NotFound() {
  return (
    <Container className="py-20 sm:py-28">
      <div className="grid items-center gap-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <div>
          <Eyebrow>404</Eyebrow>
          <h1 className="t-display-lg mt-3 font-display">No such page, and no such record.</h1>
          <p className="t-body-lg mt-4 max-w-[56ch] text-text-muted">
            That address does not match a BatonGate page. If you followed a link to a decision, the evidence ID is not in
            this ledger.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <ButtonLink href="/" variant="primary">
              Back to overview
            </ButtonLink>
            <ButtonLink href="/cockpit" variant="secondary">
              Open the cockpit
            </ButtonLink>
          </div>
          <ul className="mt-10 flex list-none flex-wrap gap-x-6 gap-y-2 p-0">
            {LINKS.map(([label, href]) => (
              <li key={href}>
                <a href={href} className="t-body text-text-muted underline underline-offset-4 hover:text-accent">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </div>
        <div aria-hidden className="select-none border-y border-line py-6 text-center lg:border-y-0 lg:border-l lg:py-0">
          <p className="font-display text-[clamp(96px,16vw,176px)] font-bold leading-none tracking-[-0.03em] text-text-dim">
            404
          </p>
          <p className="t-mono-sm mt-2 text-text-dim">route not matched</p>
        </div>
      </div>
    </Container>
  );
}
