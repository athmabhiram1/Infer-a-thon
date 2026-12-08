import { Chip } from "@/components/ui/Chip";
import type { Advisory } from "@/lib/api";
import { EM_DASH } from "@/lib/verdict";

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}
function field(v: unknown, key: string): unknown {
  return typeof v === "object" && v !== null ? (v as Record<string, unknown>)[key] : undefined;
}
const RISK_NAMES = ["low", "medium", "high"];
/** Narration from the advisory models. Labelled as advisory; it never changes the verdict. */
export function AdvisoryBlock({ summary, advisory }: { summary: string | null; advisory: Advisory | null }) {
  if (!summary && !advisory) {
    return (
      <div className="border-t border-line pt-4">
        <h3 className="t-label text-text-dim">Narration, advisory, never decides</h3>
        <p className="t-body mt-2 text-text-muted">{EM_DASH} no narration returned for this run.</p>
      </div>
    );
  }
  const mergeReady = typeof advisory?.merge_ready === "boolean" ? advisory.merge_ready : null;
  const confidence = typeof advisory?.confidence === "number" ? advisory.confidence : null;
  const blockP = num(field(advisory?.blocks_merge, "probability"));
  const riskLevel = num(field(advisory?.risk, "level"));
  const riskName = riskLevel === null ? null : RISK_NAMES[Math.min(RISK_NAMES.length, Math.max(1, Math.round(riskLevel))) - 1];
  return (
    <div className="border-t border-line pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="t-label text-text-dim">Narration, advisory, never decides</h3>
        <div className="flex flex-wrap gap-1.5">
          {mergeReady !== null && (
            <Chip tone="outline" mono title="Advisory model opinion. Python decides the verdict.">
              advisory: {mergeReady ? "merge ready" : "not merge ready"}
            </Chip>
          )}
          {confidence !== null && (
            <Chip tone="outline" mono title="Advisory model confidence">
              confidence {confidence.toFixed(2)}
            </Chip>
          )}
          {blockP !== null && (
            <Chip tone="outline" mono title="Advisory predicate: probability this change blocks merge">
              blocks merge p={blockP.toFixed(2)}
            </Chip>
          )}
          {riskName !== null && riskLevel !== null && (
            <Chip tone="outline" mono title="Advisory risk score, expected level 1 (low) to 3 (high)">
              risk {riskName} ({riskLevel.toFixed(1)})
            </Chip>
          )}
        </div>
      </div>
      {summary ? (
        <p className="t-body mt-2 max-w-[68ch] text-text-muted">{summary}</p>
      ) : (
        <p className="t-body mt-2 text-text-muted">{EM_DASH} no narration text returned.</p>
      )}
    </div>
  );
}
