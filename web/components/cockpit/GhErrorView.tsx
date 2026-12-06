import type { ReactNode } from "react";
import { CopyButton } from "@/components/ui/CopyButton";
import { formatKiB, GATE_LIMIT_BYTES, type GhError } from "@/lib/cockpit/github";

const START_CMD = "docker compose up -d --build api";
const nf = (n: number) => n.toLocaleString("en-US");

function localTime(epoch: number): string {
  return new Date(epoch * 1000).toLocaleString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit", month: "short", day: "numeric" });
}

/** Whether the server has a GitHub token, inferred from the rate-limit ceiling (60/h anonymous, 5,000/h with a token). */
export function tokenNote(limit: number | null): string {
  if (limit === null) return "Whether the API has a GITHUB_TOKEN is unknown.";
  return limit > 60
    ? `The API has a GITHUB_TOKEN configured (limit ${nf(limit)} per hour).`
    : `The API has no GITHUB_TOKEN configured (limit ${nf(limit)} per hour). Setting one raises it to 5,000 per hour.`;
}

type View = { title: string; body: ReactNode; extra?: ReactNode };

function describe(e: GhError, knownLimit: number | null): View {
  switch (e.code) {
    case "invalid_url":
      return {
        title: "That is not a GitHub pull request link",
        body: <p>Use a link of the form https://github.com/owner/repo/pull/123. Nothing was fetched.</p>,
      };
    case "not_found":
      return {
        title: "Pull request not found",
        body: (
          <>
            <p>GitHub has no public pull request at that address. If the repository is private, set GITHUB_TOKEN in .env and restart the API.</p>
            <p className="mt-2">Otherwise check the owner, repository and number.</p>
          </>
        ),
      };
    case "too_large": {
      const size = e.diff_bytes !== null ? formatKiB(e.diff_bytes) : "an unknown size (GitHub did not report it)";
      const limit = e.limit_bytes ?? GATE_LIMIT_BYTES;
      const parts: string[] = [];
      if (e.changed_files !== null) parts.push(`${nf(e.changed_files)} files`);
      if (e.additions !== null) parts.push(`+${nf(e.additions)}`);
      if (e.deletions !== null) parts.push(`-${nf(e.deletions)}`);
      return {
        title: "The diff is larger than the gate limit",
        body: (
          <>
            <p>
              This diff is {size}{parts.length > 0 ? ` (${parts.join(", ")})` : ""}. The gate limit is {formatKiB(limit)}.
            </p>
            <p className="mt-2">
              The gate fails closed on larger diffs. It refuses them rather than gating a partial diff, so no verdict is produced and nothing here counts as a pass. Pick a smaller pull request.
            </p>
          </>
        ),
      };
    }
    case "rate_limited": {
      const when = e.reset_epoch !== null ? localTime(e.reset_epoch) : null;
      return {
        title: "GitHub rate limit reached",
        body: (
          <>
            <p>{when ? `GitHub lets the API fetch again at ${when} (your local time).` : "GitHub did not say when the limit resets. Try again in a few minutes."}</p>
            <p className="mt-2">{tokenNote(e.limit ?? knownLimit)}</p>
          </>
        ),
      };
    }
    case "local_rate_limited": {
      const when = e.reset_epoch !== null ? localTime(e.reset_epoch) : null;
      return {
        title: "The API is rate limiting PR fetches",
        body: (
          <>
            <p>The BatonGate API caps how often it calls GitHub, to protect the shared GitHub quota. {when ? `Try again after ${when} (your local time).` : "Try again in a minute."}</p>
            <p className="mt-2">{tokenNote(e.limit ?? knownLimit)}</p>
          </>
        ),
      };
    }
    case "github_error":
      return { title: "GitHub returned an error", body: <p>GitHub did not answer cleanly, so no diff was fetched. Try again in a moment.</p> };
    case "bad_diff":
      return { title: "The diff could not be read", body: <p>GitHub returned something that is not a unified diff, so nothing was gated. Try another pull request.</p> };
    case "timeout":
      return { title: "GitHub timed out", body: <p>The fetch took too long and was stopped. Try again, or choose a smaller pull request.</p> };
    case "unsupported":
      return {
        title: "This API build has no PR link support",
        body: (
          <>
            <p>The running API does not know the GitHub pull request endpoint. Rebuild and restart it:</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <code className="t-mono border border-line bg-bg px-3 py-2">{START_CMD}</code>
              <CopyButton value={START_CMD} label="Copy" ariaLabel="Copy start command" />
            </div>
          </>
        ),
      };
    case "offline":
      return {
        title: "API offline",
        body: (
          <>
            <p>The cockpit cannot reach the BatonGate API, so it cannot fetch pull requests. Start it with:</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <code className="t-mono border border-line bg-bg px-3 py-2">{START_CMD}</code>
              <CopyButton value={START_CMD} label="Copy" ariaLabel="Copy start command" />
            </div>
          </>
        ),
      };
    default:
      return { title: "The API answered with an error", body: <p>No pull request was fetched, so nothing here counts as a pass.</p> };
  }
}

/** One clear sentence block per error code, with the exact remediation. All server text is rendered as plain text. */
export function GhErrorView({ error, knownLimit = null }: { error: GhError; knownLimit?: number | null }) {
  const v = describe(error, knownLimit);
  return (
    <div role="alert" data-error-code={error.code} className="border-l-4 border-red pl-4">
      <h3 className="t-headline font-display">{v.title}</h3>
      <div className="t-body mt-2 max-w-[60ch] text-text-muted">{v.body}</div>
      <p className="t-mono-sm mt-3 text-text-dim">
        {error.code}
        {error.status ? ` \u00B7 HTTP ${error.status}` : ""}
        {error.message && error.message !== `HTTP ${error.status}` && error.code !== "offline" ? ` \u00B7 ${error.message}` : ""}
      </p>
    </div>
  );
}
