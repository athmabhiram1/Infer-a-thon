"use client";

import { Button, ButtonLink } from "@/components/ui/Button";
import { Container, Eyebrow } from "@/components/ui/Section";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <Container className="py-20 sm:py-28">
      <div role="alert" className="max-w-[760px]">
        <Eyebrow>Something broke</Eyebrow>
        <h1 className="t-display-lg mt-3 font-display">This page failed to render.</h1>
        <p className="t-body-lg mt-4 max-w-[56ch] text-text-muted">
          The error happened in the web app, not in the gate. No verdict was changed and nothing was written to the ledger
          by this page.
        </p>
        {error.digest && <p className="t-mono-sm mt-3 text-text-dim">digest {error.digest}</p>}
        <div className="mt-8 flex flex-wrap gap-3">
          <Button variant="primary" onClick={reset}>
            Try again
          </Button>
          <ButtonLink href="/" variant="secondary">
            Back to overview
          </ButtonLink>
        </div>
      </div>
    </Container>
  );
}
