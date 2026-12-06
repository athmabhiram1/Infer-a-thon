import type { Metadata } from "next";
import { SreClient } from "@/components/sre/SreClient";
import { Container, Eyebrow } from "@/components/ui/Section";

export const metadata: Metadata = { title: "SRE webhook check" };

export default function SrePage() {
  return (
    <Container className="py-14 sm:py-20">
      <Eyebrow>Console</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">SRE webhook check</h1>
      <p className="t-body-lg mb-10 mt-4 max-w-[64ch] text-text-muted">
        Finds admission webhooks whose backend Service is missing or not ready. A human approves the fix, then the gate
        re-checks it.
      </p>
      <SreClient />
    </Container>
  );
}
