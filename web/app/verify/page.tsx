import { Suspense } from "react";
import type { Metadata } from "next";
import { VerifyClient } from "@/components/verify/VerifyClient";
import { Container, Eyebrow } from "@/components/ui/Section";

export const metadata: Metadata = { title: "Verify evidence" };

export default function VerifyPage() {
  return (
    <Container className="py-14 sm:py-20">
      <Eyebrow>Console</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">Verify evidence</h1>
      <p className="t-body-lg mb-10 mt-4 max-w-[62ch] text-text-muted">
        Check a decision bundle or run evidence against the live ledger on this API. Edits and forgeries fail.
      </p>
      <Suspense fallback={null}>
        <VerifyClient />
      </Suspense>
    </Container>
  );
}
