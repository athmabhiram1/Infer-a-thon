"use client";

import { Container } from "@/components/ui/Section";
import { formatMs, getRecent } from "@/lib/api";
import { usePolling } from "@/lib/hooks";
import { EM_DASH, VERDICT_GLYPH, VERDICT_TEXT } from "@/lib/verdict";

const RING = 20; // backend keeps the last 20 decisions in memory

/** One ruled mono line fed by GET /v1/_debug/recent. Offline: the real start command. */
export function LiveStrip() {
  const { data } = usePolling(getRecent, 5000);
  const ok = data?.ok ? data.data : null;
  const last = ok && ok.length > 0 ? ok[ok.length - 1] : null;
  return (
    <section aria-label="Live status" className="w-full border-y border-line bg-bg">
      <Container className="t-mono flex min-h-14 flex-wrap items-center gap-x-8 gap-y-1 py-3 text-text-muted">
        {data && !data.ok ? (
          <p>
            {data.offline ? "API offline. Start it with:" : "Recent decisions unavailable."}{" "}
            {data.offline && <code className="rounded-sm bg-surface px-2 py-0.5 text-text">docker compose up -d --build api</code>}
          </p>
        ) : (
          <>
            <p>
              <span className="text-text-dim">Last decision</span>{" "}
              {last ? (
                <>
                  {last.verdict ? (
                    <span className={VERDICT_TEXT[last.verdict]}>
                      <span aria-hidden>{VERDICT_GLYPH[last.verdict]}</span> {last.verdict}
                    </span>
                  ) : (
                    EM_DASH
                  )}{" "}
                  <span className="text-text">{last.id || EM_DASH}</span> {formatMs(last.latency)}
                </>
              ) : (
                <>{EM_DASH} {data ? "none yet this session" : "checking"}</>
              )}
            </p>
            <p>
              <span className="text-text-dim">Decisions this session</span>{" "}
              <span className="text-text">{ok ? (ok.length >= RING ? `${RING}+` : ok.length) : EM_DASH}</span>
            </p>
          </>
        )}
      </Container>
    </section>
  );
}
