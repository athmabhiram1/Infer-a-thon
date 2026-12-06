import type { Metadata } from "next";
import { VerifyClient } from "@/components/verify/VerifyClient";
import { Container, Eyebrow } from "@/components/ui/Section";

export const metadata: Metadata = { title: "Verify an evidence bundle" };

export default function VerifyPage() {
  return (
    <Container className="py-14 sm:py-20">
      <Eyebrow>Console</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">Verify an evidence bundle</h1>
      <p className="t-body-lg mb-10 mt-4 max-w-[62ch] text-text-muted">
        Check a decision bundle or run evidence file for tampering and structural problems, locally in your browser.
      </p>
      <VerifyClient />
    </Container>
  );
}
