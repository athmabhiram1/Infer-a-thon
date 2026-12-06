import { Chip } from "@/components/ui/Chip";
import { Reveal } from "@/components/ui/Reveal";
import { STATIONS } from "@/lib/stations";
import { cn } from "@/lib/cn";

/** Annotated six-row trace. Table-like grid on >=768px, stacked list below. */
export function Trace() {
  return (
    <div>
      <div
        aria-hidden
        className="t-label hidden grid-cols-[3rem_minmax(0,3fr)_minmax(0,6fr)_minmax(0,3fr)] gap-x-6 border-b border-text pb-3 text-text-muted md:grid"
      >
        <span>Step</span>
        <span>Name</span>
        <span>What it does</span>
        <span>Call</span>
      </div>
      <ol className="m-0 list-none p-0">
        {STATIONS.map((s, i) => (
          <li key={s.id}>
            <Reveal rule delay={Math.min(i, 5) * 60} className="relative">
              <div
                className={cn(
                  "grid gap-x-6 gap-y-2 py-6 md:grid-cols-[3rem_minmax(0,3fr)_minmax(0,6fr)_minmax(0,3fr)]",
                  s.sie && "border-l-4 border-accent pl-4 md:border-l-4 md:pl-3",
                  !s.sie && "border-l-4 border-transparent pl-4 md:pl-3",
                )}
              >
                <span className="t-mono text-text-dim">{String(s.n).padStart(2, "0")}</span>
                <div>
                  <h3 className="t-headline font-display">{s.name}</h3>
                  {s.model && <p className="t-mono-sm mt-1 break-all text-text-muted">{s.model}</p>}
                </div>
                <p className="t-body text-text-muted">{s.does}</p>
                <div className="md:text-right">
                  {s.sie ? (
                    <Chip tone="accent" mono>
                      SIE: {s.call}
                    </Chip>
                  ) : (
                    <Chip tone="outline" mono>
                      plain Python
                    </Chip>
                  )}
                </div>
              </div>
            </Reveal>
          </li>
        ))}
      </ol>
      <p className="t-mono-sm mt-2 border-t border-line pt-3 text-text-dim">
        Accent edge = a Superlinked SIE call returns a signal. Plain Python rows run deterministic code.
      </p>
    </div>
  );
}
