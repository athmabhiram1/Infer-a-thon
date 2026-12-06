"use client";

import { Button } from "@/components/ui/Button";
import { Container, Eyebrow } from "@/components/ui/Section";

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <Container className="py-24 sm:py-32">
      <Eyebrow>Something broke</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">This page failed to render.</h1>
      <p className="t-body-lg mt-4 max-w-[56ch] text-text-muted">
        The error was in the web app, not the gate. No verdict was changed. Try again, or reload the page.
      </p>
      <div className="mt-8">
        <Button variant="secondary" onClick={reset}>
          Try again
        </Button>
      </div>
    </Container>
  );
}
