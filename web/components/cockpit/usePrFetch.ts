"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchPr, type GhError, type PrFetch } from "@/lib/cockpit/github";

export type PrState =
  | { phase: "idle" }
  | { phase: "loading"; url: string }
  | { phase: "ok"; data: PrFetch }
  | { phase: "error"; url: string; error: GhError };

/** Owns the in-flight PR fetch. A new fetch, a clear, or unmount aborts the previous one; stale answers are dropped. */
export function usePrFetch() {
  const [state, setState] = useState<PrState>({ phase: "idle" });
  /** last GitHub rate-limit ceiling seen (60 anonymous, 5,000 with a token), used to word rate-limit errors */
  const [knownLimit, setKnownLimit] = useState<number | null>(null);
  const ctl = useRef<AbortController | null>(null);
  useEffect(() => () => ctl.current?.abort(), []);

  const load = useCallback(async (url: string): Promise<PrFetch | null> => {
    ctl.current?.abort();
    const c = new AbortController();
    ctl.current = c;
    setState({ phase: "loading", url });
    const res = await fetchPr(url, c.signal);
    if (c.signal.aborted || "aborted" in res) return null;
    if (res.ok) {
      setKnownLimit(res.data.rate_limit?.limit ?? null);
      setState({ phase: "ok", data: res.data });
      return res.data;
    }
    if (res.error.limit !== null) setKnownLimit(res.error.limit);
    setState({ phase: "error", url, error: res.error });
    return null;
  }, []);

  const clear = useCallback(() => {
    ctl.current?.abort();
    setState((s) => (s.phase === "idle" ? s : { phase: "idle" }));
  }, []);

  return { state, knownLimit, load, clear };
}
