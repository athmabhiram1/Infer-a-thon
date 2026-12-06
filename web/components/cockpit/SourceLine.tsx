import type { MouseEventHandler } from "react";
import { cn } from "@/lib/cn";
import type { PrSource } from "@/lib/api";
import { prHref } from "@/lib/cockpit/github";

/** "Source: owner/repo#N @ head_sha7", linking to the PR on GitHub. Text only; the link is built from validated parts. */
export function SourceLine({
  source,
  label = true,
  className,
  stop = false,
}: {
  source: PrSource;
  label?: boolean;
  className?: string;
  /** stop click/key events reaching a clickable table row */
  stop?: boolean;
}) {
  const onClick: MouseEventHandler = (e) => e.stopPropagation();
  return (
    <span className={cn("t-mono-sm [overflow-wrap:anywhere]", className)}>
      {label && <span className="text-text-dim">Source: </span>}
      <a
        href={prHref(source)}
        target="_blank"
        rel="noopener noreferrer"
        onClick={stop ? onClick : undefined}
        onKeyDown={stop ? (e) => e.stopPropagation() : undefined}
        className="text-accent underline underline-offset-4"
        aria-label={`Source: ${source.owner}/${source.repo} pull request ${source.number} at ${source.head_sha.slice(0, 7)}, opens GitHub in a new tab`}
      >
        {source.owner}/{source.repo}#{source.number} @ {source.head_sha.slice(0, 7)}
      </a>
    </span>
  );
}
