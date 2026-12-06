"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { callGate, verdictFromBody, type CockpitVerdict } from "@/lib/cockpit/client";
import { ghErrorFrom, type GhError } from "@/lib/cockpit/github";

export type RecheckOf = { evidence_id: string; verdict: string };

export type Run =
  | { phase: "idle" }
  | { phase: "running"; kind: "gate" | "recheck"; startedAt: number }
  | {
      phase: "done";
      kind: "gate" | "recheck";
      verdict: CockpitVerdict;
      /** HTTP 503: the API returned a RED fail-closed verdict */
      failClosed: boolean;
      /** the diff and budget that produced this verdict (needed for re-check) */
      diff: string;
      budgetCents: number;
      recheckOf: RecheckOf | null;
    }
  | { phase: "offline"; message: string }
  /** the server could not fetch/accept the PR while gating by link: shown with per-code remediation */
  | { phase: "ghError"; error: GhError }
  | { phase: "error"; status: number | null; message: string }
  | { phase: "validation"; message: string; field: "diff" | "budget" | "api" };

export const DEFAULT_BUDGET = "20";

/** Returns an error message when the budget is not a whole number >= 0. */
export function budgetError(text: string): string | null {
  return /^\d+$/.test(text.trim()) ? null : "Budget must be a whole number of cents, 0 or more.";
}

/** Owns the in-flight request. Starting a run aborts the previous one; stale responses are dropped. */
export function useGateRun() {
  const [run, setRun] = useState<Run>({ phase: "idle" });
  const ctl = useRef<AbortController | null>(null);

  useEffect(() => () => ctl.current?.abort(), []);

  const start = useCallback(
    async (
      req:
        | { kind: "gate"; diff: string; budgetCents: number }
        | { kind: "gate-pr"; prUrl: string; diff: string; budgetCents: number }
        | { kind: "recheck"; diff: string; budgetCents: number; proposalId: string },
      recheckOf: RecheckOf | null = null,
    ) => {
      ctl.current?.abort();
      const c = new AbortController();
      ctl.current = c;
      const kind = req.kind === "recheck" ? "recheck" : "gate";
      setRun({ phase: "running", kind, startedAt: Date.now() });
      const res = await callGate(req, c.signal);
      if (c.signal.aborted || "aborted" in res) return;
      if (res.ok) {
        setRun({ phase: "done", kind, verdict: res.data, failClosed: false, diff: req.diff, budgetCents: req.budgetCents, recheckOf });
        return;
      }
      if (res.status === 503) {
        const v = verdictFromBody(res.body);
        if (v) {
          setRun({ phase: "done", kind, verdict: v, failClosed: true, diff: req.diff, budgetCents: req.budgetCents, recheckOf });
          return;
        }
      }
      const body = res.body as { error?: { code?: unknown } } | null;
      if (req.kind === "gate-pr" && body && typeof body === "object" && body.error && typeof body.error.code === "string") {
        setRun({ phase: "ghError", error: ghErrorFrom(res.status, res.body) });
        return;
      }
      if (res.offline) setRun({ phase: "offline", message: res.error });
      else if (res.status === 422 || res.status === 400) setRun({ phase: "validation", message: res.error, field: "api" });
      else setRun({ phase: "error", status: res.status, message: res.error });
    },
    [],
  );

  const reset = useCallback(() => {
    ctl.current?.abort();
    setRun({ phase: "idle" });
  }, []);

  const fail = useCallback((message: string, field: "diff" | "budget") => {
    ctl.current?.abort();
    setRun({ phase: "validation", message, field });
  }, []);

  return { run, start, reset, fail };
}
