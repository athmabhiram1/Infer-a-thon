/**
 * Evidence-bundle checks — TypeScript port of scripts/check_evidence.py semantics
 * (which delegates to src/ledger/evidence.py: verify_bundle + validate_run_evidence).
 *
 * Covers BOTH bundle shapes:
 *  1. Decision bundle: {$schema:"batonGate/v1", decision_id, policy_hash,
 *     parent_evidence_id, verdict, reasons, served_by, cost_usd, diff_sha256,
 *     payload_digest, signature}
 *  2. Run evidence: {run_id, sie_server, models, guards, metering_sample,
 *     worm{path,entries,chain_valid,head_hash}, demo, warm_ms, verdict}
 *
 * Browser limits (stated honestly in the UI):
 *  - parent-link continuity can't be checked (no filesystem access) â†’ reported, not passed.
 *  - run-evidence worm chain can't be re-hashed (no ledger file) â†’ structural checks only.
 *  - no secrets are displayed: values of secret-looking keys are redacted in reasons.
 */

export type CheckResult = { pass: boolean; reasons: string[] };

const SCHEMA = "batonGate/v1";
const REQUIRED_KEYS = [
  "$schema",
  "decision_id",
  "policy_hash",
  "parent_evidence_id",
  "verdict",
  "reasons",
  "served_by",
  "cost_usd",
  "diff_sha256",
  "payload_digest",
  "signature",
] as const;
const VALID_VERDICTS = ["GREEN", "YELLOW", "RED", "BLOCK", "PARK", "ALLOW"] as const;
const RUN_REQUIRED_KEYS = [
  "run_id",
  "sie_server",
  "models",
  "guards",
  "metering_sample",
  "worm",
  "demo",
  "warm_ms",
  "verdict",
] as const;

const SECRET_KEY_RE = /(api[_-]?key|secret|token|password|passwd|pwd|auth|credential|private[_-]?key|access[_-]?key)/i;

export function redactSecrets(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(redactSecrets);
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      out[k] = SECRET_KEY_RE.test(k) ? "[REDACTED]" : redactSecrets(v);
    }
    return out;
  }
  return value;
}

async function sha256Hex(canonical: string): Promise<string> {
  const bytes = new TextEncoder().encode(canonical);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Python json.dumps(sort_keys=True) sorts nested objects too (bundles carry a nested `ledger` object). */
function sortDeep(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(sortDeep);
  if (v && typeof v === "object") {
    const o = v as Record<string, unknown>;
    return Object.fromEntries(Object.keys(o).sort().map((k) => [k, sortDeep(o[k])]));
  }
  return v;
}
function canonicalPayload(bundle: Record<string, unknown>): string {
  const body: Record<string, unknown> = {};
  for (const k of Object.keys(bundle).sort()) {
    if (k === "payload_digest" || k === "signature") continue;
    body[k] = sortDeep(bundle[k]);
  }
  // json.dumps default ensure_ascii=True: non-ASCII as lowercase \uXXXX (UTF-16 units, like Python)
  return JSON.stringify(body).replace(/[\u0080-\uffff]/g, (ch) => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));
}

export async function verifyDecisionBundle(bundle: unknown): Promise<CheckResult> {
  const reasons: string[] = [];
  if (!bundle || typeof bundle !== "object" || Array.isArray(bundle)) {
    return { pass: false, reasons: ["bundle-not-a-dict"] };
  }
  const b = bundle as Record<string, unknown>;
  for (const key of REQUIRED_KEYS) {
    if (!(key in b)) reasons.push(`missing-key:${key}`);
  }
  if (reasons.length > 0) return { pass: false, reasons };
  if (b.$schema !== SCHEMA) reasons.push("bad-schema");
  if (typeof b.decision_id !== "string" || !b.decision_id) reasons.push("bad-decision-id");
  if (!VALID_VERDICTS.includes(b.verdict as (typeof VALID_VERDICTS)[number])) reasons.push("bad-verdict");
  if (!Array.isArray(b.reasons)) reasons.push("bad-reasons");
  const cost = b.cost_usd;
  if (
    cost !== null &&
    cost !== undefined &&
    (typeof cost !== "number" || !Number.isFinite(cost) || cost < 0)
  ) {
    reasons.push("bad-cost-usd");
  }
  if (typeof b.payload_digest !== "string") {
    reasons.push("bad-payload-digest");
  } else {
    try {
      const actual = await sha256Hex(canonicalPayload(b));
      if (actual !== b.payload_digest) reasons.push("digest-mismatch (tampered)");
    } catch {
      reasons.push("digest-error (could not hash)");
    }
  }
  const sig = b.signature;
  if (!sig || typeof sig !== "object" || !("unsigned" in (sig as Record<string, unknown>))) {
    reasons.push("bad-signature-envelope");
  } else if ((sig as Record<string, unknown>).unsigned === true) {
    reasons.push("note: UNSIGNED fallback signature — flagged, not fabricated");
  }
  if (b.parent_evidence_id !== null && b.parent_evidence_id !== undefined) {
    reasons.push(
      "note: parent-link continuity NOT verifiable in browser (no filesystem access) — check out parent bundle separately"
    );
  }
  const fail = reasons.some((r) => !r.startsWith("note:"));
  return { pass: !fail, reasons: reasons.length > 0 ? reasons : ["ok"] };
}

export function verifyRunEvidence(evidence: unknown): CheckResult {
  const reasons: string[] = [];
  if (!evidence || typeof evidence !== "object" || Array.isArray(evidence)) {
    return { pass: false, reasons: ["evidence must be a JSON object"] };
  }
  const e = evidence as Record<string, unknown>;
  for (const key of RUN_REQUIRED_KEYS) {
    if (!(key in e)) reasons.push(`missing-key:${key}`);
  }
  if (reasons.length > 0) return { pass: false, reasons };
  const worm = e.worm;
  if (!worm || typeof worm !== "object" || ["path", "entries", "chain_valid", "head_hash"].some((k) => !(k in (worm as Record<string, unknown>)))) {
    return { pass: false, reasons: ["bad-worm-envelope"] };
  }
  const w = worm as Record<string, unknown>;
  if (typeof e.run_id !== "string" || !e.run_id) reasons.push("bad-run-id");
  if (!w || typeof w !== "object") reasons.push("bad-worm");
  if (typeof w.path !== "string" || !w.path) reasons.push("bad-worm-path");
  if (typeof w.entries !== "number" || !Number.isInteger(w.entries) || w.entries < 0) reasons.push("bad-worm-entries");
  if (typeof w.chain_valid !== "boolean") reasons.push("bad-worm-chain_valid");
  if (!Array.isArray(e.models) || !Array.isArray(e.guards)) reasons.push("bad-models-or-guards");
  if (e.metering_sample !== null && e.metering_sample !== undefined && typeof e.metering_sample !== "object") {
    reasons.push("bad-metering_sample");
  }
  if (!Array.isArray(e.demo)) {
    reasons.push("bad-demo");
  } else {
    const actions = new Set<string>();
    let demoOk = true;
    for (const item of e.demo as unknown[]) {
      if (!item || typeof item !== "object" || typeof (item as Record<string, unknown>).action !== "string") {
        demoOk = false;
        break;
      }
      actions.add((item as Record<string, unknown>).action as string);
    }
    if (!demoOk) reasons.push("bad-demo-actions");
    else if (!["GREEN", "RED", "SRE"].every((a) => actions.has(a))) {
      reasons.push("demo-missing-required-actions (need GREEN, RED, SRE)");
    }
  }
  const warm = e.warm_ms;
  const warmOk = typeof warm === "number" && Number.isInteger(warm) && warm >= 0;
  if (!warmOk) reasons.push("bad-warm_ms (must be a non-negative integer)");
  reasons.push("note: worm chain re-hash NOT performed in browser (no ledger file) — structural checks only");
  // Verdict consistency against the claims inside the bundle itself.
  const claimedChain = w.chain_valid === true;
  const demoActions = Array.isArray(e.demo)
    ? new Set(
        (e.demo as Record<string, unknown>[])
          .filter((d) => d && typeof d.action === "string")
          .map((d) => d.action as string)
      )
    : new Set<string>();
  const expected =
    claimedChain && ["GREEN", "RED", "SRE"].every((a) => demoActions.has(a)) && warmOk ? "PASS" : "FAIL";
  if (e.verdict !== expected) {
    reasons.push(`verdict-mismatch: bundle claims ${JSON.stringify(e.verdict)}, expected ${expected} from its own fields`);
  }
  const fail = reasons.some((r) => !r.startsWith("note:"));
  return { pass: !fail, reasons: reasons.length > 0 ? reasons : ["ok"] };
}

export async function verifyBundleInput(input: unknown): Promise<CheckResult & { kind: string }> {
  if (input && typeof input === "object" && !Array.isArray(input) && "run_id" in (input as Record<string, unknown>)) {
    const r = verifyRunEvidence(input);
    return { ...r, kind: "run-evidence" };
  }
  const r = await verifyDecisionBundle(input);
  return { ...r, kind: "decision-bundle" };
}
