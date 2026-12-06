export type Station = {
  id: string;
  n: number;
  name: string;
  /** SIE model id, null for plain Python stations. */
  model: string | null;
  /** SIE call kind, or "plain Python". */
  call: "plain Python" | "extract" | "chat_completions" | "encode" | "score";
  sie: boolean;
  does: string;
};

export const STATIONS: readonly Station[] = [
  { id: "veto", n: 1, name: "Deterministic veto", model: null, call: "plain Python", sie: false,
    does: "Secrets, lockfile and path rules run first. A hit blocks without asking any model." },
  { id: "pii", n: 2, name: "PII extract", model: "fastino/gliner2-large-v1", call: "extract", sie: true,
    does: "Extracts personal data spans so they can be redacted and counted." },
  { id: "guard", n: 3, name: "Safety guard", model: "Qwen/Qwen3Guard-Gen-4B", call: "chat_completions", sie: true,
    does: "Classifies the diff as safe, controversial or unsafe. Unparsed output never becomes GREEN." },
  { id: "leak", n: 4, name: "Leak scan", model: "BAAI/bge-m3", call: "encode", sie: true,
    does: "Embeds hunks and compares them against known-sensitive material." },
  { id: "route", n: 5, name: "Route and rerank", model: "Qwen/Qwen3-Reranker-4B", call: "score", sie: true,
    does: "Scores the change against fast-lane and quarantine descriptions to pick a route." },
  { id: "policy", n: 6, name: "Policy decides", model: null, call: "plain Python", sie: false,
    does: "Plain Python merges the signals under fixed rules and writes the receipt." },
] as const;

/** Advisory models: shown separately, never on the verdict path. */
export const ADVISORY = [
  { id: "narrate", name: "Narrate", model: "Qwen/Qwen3.5-4B", call: "chat_completions" as const },
  { id: "decide", name: "Decide (advisory)", model: "fastino/GLiNER2.5-Decide", call: "extract" as const },
] as const;

/** "skipped": an earlier station blocked, so this one never ran. */
export type StationState = "waiting" | "asking" | "passed" | "failed" | "skipped";
