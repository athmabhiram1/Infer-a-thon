import type { Metadata } from "next";
import { RunLocally } from "@/components/run-locally/RunLocally";
import { Container, Eyebrow } from "@/components/ui/Section";

export const metadata: Metadata = { title: "Run locally" };

export default function RunLocallyPage() {
  return (
    <Container className="py-14 sm:py-20">
      <Eyebrow>Setup</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">Run it on your machine</h1>
      <p className="t-body-lg mb-10 mt-4 max-w-[62ch] text-text-muted">
        Four commands from clone to a verified ledger. The panel on the right reads your API live.
      </p>
      <RunLocally />
    </Container>
  );
}
