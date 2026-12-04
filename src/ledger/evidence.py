"""Evidence pack — cryptographically traceable closed-loop bundles.

Bundle file: evidence/DECISION_ID.json with:
  $schema: "batonGate/v1"
  decision_id, policy_hash, parent_evidence_id (null for root, set on re-gates),
  verdict, reasons, served_by, cost_usd, diff_sha256 (+ diff_bytes),
  payload_digest (tamper-evident self-hash), signature envelope.

sign(): cosign binary if present via shutil.which, else fallback
  {"unsigned": True, "reason": ...} — NEVER a fake signature.
verify_bundle(): schema + digest + parent-link continuity check.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile

from .worm import head_hash, verify as verify_worm

SCHEMA = "batonGate/v1"
POLICY_PATH = "policies/guard.yaml"

REQUIRED_KEYS = (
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
)

VALID_VERDICTS = ("GREEN", "YELLOW", "RED", "BLOCK", "PARK", "ALLOW")
RUN_REQUIRED_KEYS = (
    "run_id", "sie_server", "models", "guards", "metering_sample", "worm",
    "demo", "warm_ms", "verdict",
)


def policy_hash(path: str = POLICY_PATH) -> str:
    """sha256 of the frozen policy file. 'missing' if unreadable (never crash)."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except (FileNotFoundError, OSError):
        return "missing"


def _payload_digest(bundle: dict) -> str:
    body = {k: v for k, v in bundle.items() if k not in ("payload_digest", "signature")}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def pack(
    decision_id: str,
    verdict: str,
    reasons: list,
    served_by: str | None,
    cost: float | None,
    diff: str,
    parent_evidence_id: str | None = None,
    policy_hash_value: str | None = None,
) -> dict:
    """Build an unsigned evidence bundle dict (call sign() next)."""
    diff_bytes = len(diff.encode())
    bundle = {
        "$schema": SCHEMA,
        "decision_id": decision_id,
        "policy_hash": policy_hash_value if policy_hash_value is not None else policy_hash(),
        "parent_evidence_id": parent_evidence_id,
        "verdict": verdict,
        "reasons": list(reasons),
        "served_by": served_by,
        "cost_usd": float(cost) if cost is not None else None,
        "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(),
        "diff_bytes": diff_bytes,
    }
    bundle["payload_digest"] = _payload_digest(bundle)
    bundle["signature"] = {"unsigned": True, "reason": "not-yet-signed"}
    return bundle


def sign(bundle: dict) -> dict:
    """Attach a signature envelope. cosign binary if present, else unsigned fallback.

    NEVER fabricates a signature: without cosign the bundle is explicitly
    marked {"unsigned": True, "reason": ...}.
    """
    out = dict(bundle)
    payload = json.dumps(
        {k: v for k, v in out.items() if k != "signature"},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    cosign = shutil.which("cosign")
    if cosign is None:
        out["signature"] = {
            "unsigned": True,
            "reason": "cosign-not-found (offline fallback, no signature fabricated)",
        }
        return out
    try:
        with tempfile.TemporaryDirectory(prefix="batongate_sign_") as tmp:
            payload_path = os.path.join(tmp, "payload.json")
            bundle_path = os.path.join(tmp, "payload.sigstore.json")
            with open(payload_path, "wb") as f:
                f.write(payload)
            proc = subprocess.run(
                [cosign, "sign-blob", "--bundle", bundle_path, payload_path],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode != 0:
                out["signature"] = {
                    "unsigned": True,
                    "reason": f"cosign-failed: {(proc.stderr or proc.stdout or '')[:200]}",
                }
                return out
            try:
                with open(bundle_path, encoding="utf-8") as f:
                    sig_bundle = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError, OSError):
                sig_bundle = {"bundle_path": bundle_path}
        out["signature"] = {
            "unsigned": False,
            "tool": "cosign",
            "reason": "cosign sign-blob bundle",
            "bundle": sig_bundle,
        }
        return out
    except Exception as exc:  # never crash the gate on signing
        out["signature"] = {"unsigned": True, "reason": f"cosign-error: {exc}"}
        return out


def verify_bundle(bundle: dict, evidence_dir: str = "evidence") -> tuple[bool, str]:
    """Validate schema + self-digest + parent-link continuity.

    Returns (ok, reason). Unsigned fallback still verifies (ok=True) but is
    flagged via bundle['signature']['unsigned'] — callers must surface it.
    """
    if not isinstance(bundle, dict):
        return False, "bundle-not-a-dict"
    for key in REQUIRED_KEYS:
        if key not in bundle:
            return False, f"missing-key:{key}"
    if bundle.get("$schema") != SCHEMA:
        return False, "bad-schema"
    if not isinstance(bundle.get("decision_id"), str) or not bundle["decision_id"]:
        return False, "bad-decision-id"
    if bundle.get("verdict") not in VALID_VERDICTS:
        return False, "bad-verdict"
    if not isinstance(bundle.get("reasons"), list):
        return False, "bad-reasons"
    cost = bundle.get("cost_usd")
    if cost is not None and (
        not isinstance(cost, (int, float))
        or isinstance(cost, bool)
        or not math.isfinite(float(cost))
        or cost < 0
    ):
        return False, "bad-cost-usd"
    if not isinstance(bundle.get("payload_digest"), str):
        return False, "bad-payload-digest"
    if _payload_digest(bundle) != bundle["payload_digest"]:
        return False, "digest-mismatch (tampered)"
    sig = bundle.get("signature")
    if not isinstance(sig, dict) or "unsigned" not in sig:
        return False, "bad-signature-envelope"
    parent = bundle.get("parent_evidence_id")
    if parent is not None:
        if not isinstance(parent, str) or not parent:
            return False, "bad-parent-id"
        parent_path = os.path.join(evidence_dir, f"{parent}.json")
        if not os.path.exists(parent_path):
            return False, f"parent-missing:{parent}"
        try:
            with open(parent_path, encoding="utf-8") as f:
                parent_bundle = json.load(f)
        except (json.JSONDecodeError, OSError):
            return False, "parent-unreadable"
        ok, reason = verify_bundle(parent_bundle, evidence_dir)
        if not ok:
            return False, f"parent-invalid:{reason}"
    return True, "ok"


def write_bundle(bundle: dict, evidence_dir: str = "evidence") -> str:
    """Write evidence/DECISION_ID.json. Returns the path written."""
    os.makedirs(evidence_dir, exist_ok=True)
    path = os.path.join(evidence_dir, f"{bundle['decision_id']}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2, sort_keys=True)
        f.write("\n")
    return path


def load_bundle(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_run_evidence(
    *,
    run_id: str,
    sie_server: dict,
    models: list,
    guards: list,
    metering_sample: dict | None,
    worm_path: str,
    demo: list,
    warm_ms: int | None,
) -> dict:
    """Build the required run-level evidence document without inventing metrics."""
    chain_valid = verify_worm(worm_path)
    entries = 0
    if chain_valid:
        with open(worm_path, encoding="utf-8") as ledger:
            entries = sum(1 for line in ledger if line.strip())
    has_warm_measurement = (
        isinstance(warm_ms, int) and not isinstance(warm_ms, bool) and warm_ms >= 0
    )
    has_required_demo_actions = _has_required_demo_actions(demo)
    verdict = (
        "PASS"
        if chain_valid and has_required_demo_actions and has_warm_measurement
        else "FAIL"
    )
    return {
        "run_id": run_id,
        "sie_server": dict(sie_server),
        "models": list(models),
        "guards": list(guards),
        "metering_sample": metering_sample,
        "worm": {
            "path": worm_path,
            "entries": entries,
            "chain_valid": chain_valid,
            "head_hash": head_hash(worm_path),
        },
        "demo": list(demo),
        "warm_ms": warm_ms,
        "verdict": verdict,
    }


def validate_run_evidence(evidence: object) -> bool:
    """Validate the mandatory run-evidence shape and its internally honest verdict."""
    if not isinstance(evidence, dict) or any(key not in evidence for key in RUN_REQUIRED_KEYS):
        return False
    worm = evidence.get("worm")
    if not isinstance(worm, dict) or set(("path", "entries", "chain_valid", "head_hash")) - set(worm):
        return False
    if not isinstance(evidence["run_id"], str) or not evidence["run_id"]:
        return False
    if not isinstance(evidence["sie_server"], dict):
        return False
    if not isinstance(evidence["models"], list) or not isinstance(evidence["guards"], list):
        return False
    if evidence["metering_sample"] is not None and not isinstance(evidence["metering_sample"], dict):
        return False
    demo_actions = _demo_actions(evidence["demo"])
    if demo_actions is None:
        return False
    warm_ms = evidence["warm_ms"]
    if warm_ms is not None and (
        not isinstance(warm_ms, int) or isinstance(warm_ms, bool) or warm_ms < 0
    ):
        return False
    worm_path = worm.get("path")
    entries = worm.get("entries")
    if not isinstance(worm_path, str) or not worm_path:
        return False
    if not isinstance(entries, int) or isinstance(entries, bool) or entries < 0:
        return False
    if not isinstance(worm.get("chain_valid"), bool):
        return False
    actual_chain_valid = verify_worm(worm_path)
    actual_entries = 0
    if actual_chain_valid:
        try:
            with open(worm_path, encoding="utf-8") as ledger:
                actual_entries = sum(1 for line in ledger if line.strip())
        except OSError:
            return False
    actual_head = head_hash(worm_path)
    if (
        worm["chain_valid"] != actual_chain_valid
        or entries != actual_entries
        or worm.get("head_hash") != actual_head
    ):
        return False
    is_warm = isinstance(warm_ms, int) and not isinstance(warm_ms, bool)
    has_required_actions = {"GREEN", "RED", "SRE"}.issubset(demo_actions)
    expected = (
        "PASS"
        if actual_chain_valid and has_required_actions and is_warm
        else "FAIL"
    )
    return evidence["verdict"] == expected


def _has_required_demo_actions(demo: object) -> bool:
    actions = _demo_actions(demo)
    return actions is not None and {"GREEN", "RED", "SRE"}.issubset(actions)


def _demo_actions(demo: object) -> set[str] | None:
    if not isinstance(demo, list):
        return None
    actions: set[str] = set()
    for item in demo:
        if not isinstance(item, dict):
            return None
        action = item.get("action")
        if not isinstance(action, str) or not action:
            return None
        actions.add(action)
    return actions


# ---- Backwards-compat shims for the pre-lane scripts -----------------------


def build_stub(decision_id: str) -> dict:
    """Legacy shim: minimal bundle for old callers (pack with empty verdict)."""
    b = pack(decision_id, "YELLOW", ["stub"], None, 0.0, "")
    return {"id": decision_id, "schema": SCHEMA, "worm": {}, "bundle": b}


def validate(ev: dict) -> bool:
    """Legacy shim: old evidence.json shape OR new bundle shape."""
    if isinstance(ev, dict) and "$schema" in ev:
        ok, _ = verify_bundle(ev)
        return ok
    bundle = (ev or {}).get("bundle") if isinstance(ev, dict) else None
    if isinstance(bundle, dict):
        ok, _ = verify_bundle(bundle)
        return ok
    return False
