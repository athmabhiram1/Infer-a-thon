import { CopyButton } from "@/components/ui/CopyButton";

export const START_COMMAND = "docker compose up -d --build api";

/** Full-width offline state for API-critical pages. */
export function OfflineNotice({ what }: { what: string }) {
  return (
    <div role="status" className="border border-line border-l-4 border-l-accent bg-surface px-5 py-5">
      <p className="t-headline font-display">API offline</p>
      <p className="t-body mt-2 max-w-[62ch] text-text-muted">
        {what} could not be loaded because the BatonGate API did not answer. Nothing is shown rather than guessing. Start it with:
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <code className="t-mono border border-line bg-bg px-3 py-2">{START_COMMAND}</code>
        <CopyButton value={START_COMMAND} label="Copy command" variant="secondary" />
      </div>
    </div>
  );
}