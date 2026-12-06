"use client";

import Link from "next/link";
import { getModels, type ModelInfo, type ModelStatus } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { cn } from "@/lib/cn";
import { Skeleton } from "@/components/ui/Skeleton";
import { EM_DASH } from "@/lib/verdict";

const MARK: Record<ModelStatus, { glyph: string; label: string; cls: string }> = {
  loaded: { glyph: "\u25A0", label: "loaded", cls: "text-accent" },
  not_observed: { glyph: "\u25A1", label: "not observed", cls: "text-text-muted" },
  unknown: { glyph: EM_DASH, label: "unknown", cls: "text-text-dim" },
};

function Row({ m }: { m: ModelInfo }) {
  const mark = MARK[m.status];
  return (
    <li className="border-b border-line py-3 last:border-b-0">
      <div className="flex items-start justify-between gap-3">
        <p className="t-mono-sm min-w-0 font-medium text-text [overflow-wrap:anywhere]">{m.id}</p>
        <span className={cn("t-mono-sm shrink-0 whitespace-nowrap", mark.cls)}>
          <span aria-hidden>{mark.glyph} </span>
          {mark.label}
        </span>
      </div>
      <p className="t-mono-sm mt-0.5 text-text-dim">
        {m.role ?? EM_DASH}
        {m.sie_call ? ` \u00B7 SIE ${m.sie_call}` : ""}
      </p>
    </li>
  );
}

/** Right rail: models on the verdict path (group "gate") and advisory models, from /v1/models. */
export function ModelsRail() {
  const { result, loading } = useApi(getModels, []);
  const models = result?.ok ? result.data : null;
  const gate = models?.filter((m) => m.group === "gate") ?? [];
  const advisory = models?.filter((m) => m.group === "advisory") ?? [];
  return (
    <aside aria-labelledby="models-rail-h" className="border border-line">
      <div className="border-b border-line px-4 py-3">
        <h2 id="models-rail-h" className="t-label text-text-dim">
          SIE models in path
        </h2>
      </div>
      <div className="px-4">
        {!result && loading && (
          <div className="space-y-3 py-4" aria-busy="true">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-4 w-full" />
          </div>
        )}
        {result && !result.ok && (
          <p className="t-body py-4 text-text-muted">
            {EM_DASH} models unavailable ({result.error}).
          </p>
        )}
        {models && gate.length === 0 && <p className="t-body py-4 text-text-muted">{EM_DASH} no gate models reported.</p>}
        {gate.length > 0 && <ul className="m-0 list-none p-0">{gate.map((m) => <Row key={m.id + m.role} m={m} />)}</ul>}
      </div>
      {advisory.length > 0 && (
        <div className="border-t border-line px-4 pb-1">
          <p className="t-label pt-3 text-text-dim">Advisory, never decides</p>
          <ul className="m-0 list-none p-0">{advisory.map((m) => <Row key={m.id + m.role} m={m} />)}</ul>
        </div>
      )}
      <div className="border-t border-line px-4 py-3">
        <Link href="/models" className="t-body font-bold text-accent underline underline-offset-4">
          All models
        </Link>
      </div>
    </aside>
  );
}
