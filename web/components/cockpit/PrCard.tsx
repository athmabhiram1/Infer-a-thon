import { useMemo } from "react";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Skeleton } from "@/components/ui/Skeleton";
import { formatKiB, prHref, type PrFetch } from "@/lib/cockpit/github";

const nf = (n: number) => n.toLocaleString("en-US");

/** Placeholder while the PR is fetched. */
export function PrCardSkeleton() {
  return (
    <div aria-hidden className="space-y-3 border border-line p-4">
      <Skeleton className="h-5 w-3/4" />
      <Skeleton className="h-3 w-1/2" />
      <Skeleton className="h-3 w-2/3" />
      <Skeleton className="mt-4 h-[200px] w-full" />
    </div>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline gap-1.5">
      <dt className="text-text-dim">{label}</dt>
      <dd className="m-0 text-text">{children}</dd>
    </div>
  );
}

/** PR metadata. Title, author and every other field are untrusted text and are rendered only as React text nodes. */
export function PrCard({ data, onRefetch, busy }: { data: PrFetch; onRefetch: () => void; busy: boolean }) {
  const { source: s, pr } = data;
  const rate = data.rate_limit;
  const lines = useMemo(() => (data.diff.length === 0 ? 0 : data.diff.split("\n").length), [data.diff]);
  return (
    <article aria-label="Fetched pull request">
      <div className="space-y-2 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h3 className="t-body min-w-0 flex-1 font-bold [overflow-wrap:anywhere]">{pr.title || "(untitled)"}</h3>
          <Button size="sm" variant="ghost" onClick={onRefetch} disabled={busy}>
            Re-fetch
          </Button>
        </div>
        <p className="t-mono-sm m-0 [overflow-wrap:anywhere]">
          <a href={prHref(s)} target="_blank" rel="noopener noreferrer" className="text-accent underline underline-offset-4" aria-label={`${s.owner}/${s.repo} pull request ${s.number} on GitHub, opens in a new tab`}>
            {s.owner}/{s.repo}#{s.number}
          </a>
          {pr.author && <span className="text-text-muted"> by {pr.author}</span>}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {pr.state && <Chip tone="neutral">{pr.state}</Chip>}
          {pr.draft && <Chip tone="outline">draft</Chip>}
          {data.cached && <Chip tone="outline">cached</Chip>}
        </div>
        <dl className="t-mono-sm m-0 flex flex-wrap gap-x-5 gap-y-1">
          {pr.additions !== null && pr.deletions !== null && (
            <Stat label="lines">
              +{nf(pr.additions)} &minus;{nf(pr.deletions)}
            </Stat>
          )}
          {pr.changed_files !== null && <Stat label="files">{nf(pr.changed_files)}</Stat>}
          {pr.commits !== null && <Stat label="commits">{nf(pr.commits)}</Stat>}
          <Stat label="head">{s.head_sha.slice(0, 7)}</Stat>
        </dl>
        <p className="t-mono-sm m-0 text-text-dim">
          {data.cached ? "Served from the API cache, no new GitHub call." : "Fetched from GitHub just now."}
          {rate ? ` GitHub quota ${nf(rate.remaining)} of ${nf(rate.limit)}.` : ""}
        </p>
      </div>
      <div className="border-t border-line">
        <div className="t-mono-sm flex flex-wrap justify-between gap-2 px-4 py-2 text-text-dim">
          <span>Diff preview (read only)</span>
          <span>
            {nf(lines)} lines, {formatKiB(data.diff_bytes)}
          </span>
        </div>
      </div>
    </article>
  );
}

/** Read-only line-numbered diff. Starts at the top. The scroll box is absolutely sized so a long diff never stretches the column. */
export function DiffPreview({ diff }: { diff: string }) {
  const { text, numbers } = useMemo(() => {
    const parts = diff.split("\n");
    if (parts.length > 1 && parts[parts.length - 1] === "") parts.pop();
    return { text: parts.join("\n"), numbers: parts.map((_, i) => i + 1).join("\n") };
  }, [diff]);
  return (
    <div className="relative min-h-[260px] flex-1 border-t border-line bg-bg">
      <div
        role="region"
        aria-label="Diff preview, read only"
        tabIndex={0}
        className="absolute inset-0 flex overflow-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
      >
        <div
          aria-hidden
          className="t-mono-sm sticky left-0 w-12 shrink-0 select-none whitespace-pre border-r border-line bg-surface py-3 pr-2 text-right text-text-dim"
          style={{ lineHeight: "20px" }}
        >
          {numbers}
        </div>
        <pre className="t-mono m-0 min-w-0 whitespace-pre px-3 py-3 text-text" style={{ lineHeight: "20px" }}>
          {text}
        </pre>
      </div>
    </div>
  );
}
