"use client";

import { Chip, VerdictChip } from "@/components/ui/Chip";
import { Section } from "@/components/ui/Section";
import { useInView } from "@/lib/hooks";
import type { Verdict } from "@/lib/verdict";

export type FailRule = { situation: string; verdict?: Verdict; word?: string; extra?: string };

/** Same data feeds the fail-closed matrix on /how-it-works. */
export const FAIL_CLOSED_RULES: readonly FailRule[] = [
  { situation: "No warm-up receipt", verdict: "RED" },
  { situation: "Guard output unparsed", word: "never GREEN" },
  { situation: "Secret in diff", verdict: "RED", extra: "and redacted" },
  { situation: "Over budget", verdict: "RED" },
  { situation: "Unknown blast radius", verdict: "YELLOW", extra: "at best" },
  { situation: "Ledger write fails", verdict: "RED" },
];

/** Ink band (Night colours in either theme). Chips take their verdict colour in sequence as it enters view. */
export function FailClosed() {
  const { ref, inView } = useInView<HTMLUListElement>({ rootMargin: "0px 0px -15% 0px" });
  return (
    <Section variant="ink" labelledBy="fail-closed-title">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
        <div>
          <p className="t-label text-accent">Fails closed</p>
          <h2 id="fail-closed-title" className="t-display-lg mt-3 font-display">
            Missing signal, blocked merge.
          </h2>
          <p className="t-body-lg mt-5 max-w-[46ch] text-text-muted">
            Models return signals; Python enforces invariants. Any missing signal, unparsed guard output, or budget breach blocks the merge.
          </p>
        </div>
        <ul ref={ref} className="m-0 list-none border-t border-line p-0">
          {FAIL_CLOSED_RULES.map((r, i) => (
            <li key={r.situation} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line py-4">
              <span className="t-body-lg text-text">{r.situation}</span>
              <span className="flex items-center gap-2">
                {r.verdict ? (
                  <VerdictChip
                    verdict={r.verdict}
                    // before entering view the chip is neutral; verdict colour arrives in sequence
                    className={inView ? "" : "!border-line !bg-surface !text-text-muted"}
                    style={{ transitionDelay: inView ? `${i * 160}ms` : "0ms" }}
                  />
                ) : (
                  <Chip tone={inView ? "accent" : "neutral"} style={{ transitionDelay: inView ? `${i * 160}ms` : "0ms" }}>
                    {r.word}
                  </Chip>
                )}
                {r.extra && <span className="t-mono-sm text-text-muted">{r.extra}</span>}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </Section>
  );
}
