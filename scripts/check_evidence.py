"""Check evidence bundle(s). Exit 0 iff PASS, 1 on any FAIL.

Validates: $schema, required keys + self-digest (tamper), and parent-link
continuity (parent_evidence_id file must exist and itself verify).

Usage:
  python scripts/check_evidence.py evidence/ev_abc.json   # single bundle
  python scripts/check_evidence.py evidence/               # whole dir
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ledger.evidence import validate_run_evidence, verify_bundle  # noqa: E402


def check_file(path: str, evidence_dir: str) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            bundle = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        print(f"FAIL {path}: unreadable ({exc})")
        return False
    if not isinstance(bundle, dict):
        print(f"FAIL {path}: evidence must be a JSON object")
        return False
    if validate_run_evidence(bundle):
        print(f"PASS {path}: run evidence verified")
        return True
    if "run_id" in bundle:
        why = "evidence verdict is FAIL (invalid chain, missing GREEN/RED/SRE demo actions, or no warm_ms)" if bundle.get("verdict") == "FAIL" else "malformed or tampered run evidence"; print(f"FAIL {path}: {why}")
        return False
    ok, reason = verify_bundle(bundle, evidence_dir)
    unsigned = isinstance(bundle.get("signature"), dict) and bundle["signature"].get("unsigned")
    flag = " [UNSIGNED fallback flagged]" if unsigned else ""
    if ok:
        print(f"PASS {path}: {reason}{flag}")
        return True
    print(f"FAIL {path}: {reason}{flag}")
    return False


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "evidence/evidence.json"
    if os.path.isdir(target):
        files = sorted(
            os.path.join(target, n)
            for n in os.listdir(target)
            if n.endswith(".json")
        )
        if not files:
            print(f"FAIL {target}: no evidence bundles found (build them with scripts/build_evidence.py after the gate has produced ledger verdicts; nothing is fabricated)")
            return 1
        results = [check_file(p, target) for p in files]
        print("EVIDENCE PASS" if all(results) else "EVIDENCE FAIL")
        return 0 if all(results) else 1
    evidence_dir = os.path.dirname(target) or "evidence"
    ok = check_file(target, evidence_dir)
    print("EVIDENCE PASS" if ok else "EVIDENCE FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
