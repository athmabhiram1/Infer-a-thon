"use client";

import { Button } from "@/components/ui/Button";
import { CopyButton } from "@/components/ui/CopyButton";
import { Container, Eyebrow } from "@/components/ui/Section";

export const START_API_COMMAND = "docker compose up -d --build api";

/**
 * Full-page "API offline" state. Export for pages that cannot show anything useful without the API
 * (Cockpit, Ledger, Evals, Models). `onRetry` should re-run the page's own request.
 */
export function ApiOffline({
  onRetry,
  detail,
  title = "The API is not answering.",
}: {
  onRetry?: () => void;
  /** optional one-line reason, e.g. the error text from the failed request */
  detail?: string;
  title?: string;
}) {
  return (
    <Container className="py-20 sm:py-28">
      <div role="alert" className="max-w-[760px]">
        <Eyebrow>API offline</Eyebrow>
        <h1 className="t-display-lg mt-3 font-display">{title}</h1>
        <p className="t-body-lg mt-4 max-w-[60ch] text-text-muted">
          This page needs live data from the BatonGate API, and the request did not complete. Nothing here is shown from
          memory, so it stays empty until the API is back.
        </p>
        {detail && <p className="t-mono-sm mt-3 text-text-dim">{detail}</p>}

        <p className="t-label mt-10 text-text-muted">Start it with</p>
        <div className="mt-2 flex items-stretch border border-line bg-surface">
          <code className="t-mono min-w-0 flex-1 overflow-x-auto whitespace-nowrap px-4 py-3 text-text">
            {START_API_COMMAND}
          </code>
          <div className="flex items-center border-l border-line px-2">
            <CopyButton value={START_API_COMMAND} label="Copy" ariaLabel="Copy the start command" />
          </div>
        </div>
        <div className="mt-6 flex flex-wrap gap-3">
          <Button variant="primary" onClick={onRetry ?? (() => window.location.reload())}>
            Retry
          </Button>
        </div>
      </div>
    </Container>
  );
}
