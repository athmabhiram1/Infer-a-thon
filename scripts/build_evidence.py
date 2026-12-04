"""Build evidence bundle: evidence/DECISION_ID.json via pack()+sign().

Examples:
  python scripts/build_evidence.py --decision-id ev_demo --verdict RED \\
      --reasons secret input_too_large --diff-file patch.diff
  python scripts/build_evidence.py --decision-id ev1 --verdict GREEN --diff "rename a"
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ledger.evidence import pack, sign, write_bundle  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Build signed evidence bundle.")
    ap.add_argument("--decision-id", default="ev_demo")
    ap.add_argument("--verdict", default="RED",
                    choices=["GREEN", "YELLOW", "RED", "BLOCK", "PARK", "ALLOW"])
    ap.add_argument("--reasons", nargs="*", default=["manual-build"])
    ap.add_argument("--served-by", default=None)
    ap.add_argument("--cost", type=float, default=0.0)
    ap.add_argument("--diff", default="")
    ap.add_argument("--diff-file", default=None)
    ap.add_argument("--parent", default=None,
                    help="parent evidence id (set on re-gates, omit for root verdicts)")
    ap.add_argument("--policy-hash", default=None)
    # Backwards compat with the pre-lane Makefile/script.
    ap.add_argument("--worm", default=None)
    ap.add_argument("--out", default="evidence")
    args = ap.parse_args()

    diff = args.diff
    if args.diff_file:
        with open(args.diff_file, encoding="utf-8", errors="replace") as f:
            diff = f.read()

    bundle = pack(
        args.decision_id,
        args.verdict,
        args.reasons,
        args.served_by,
        args.cost,
        diff,
        parent_evidence_id=args.parent,
        policy_hash_value=args.policy_hash,
    )
    bundle = sign(bundle)

    out = args.out
    if out.endswith(".json"):
        evidence_dir = os.path.dirname(out) or "evidence"
        os.makedirs(evidence_dir, exist_ok=True)
        import json

        with open(out, "w", encoding="utf-8") as f:
            json.dump(bundle, f, indent=2, sort_keys=True)
            f.write("\n")
        path = out
    else:
        path = write_bundle(bundle, out)
    sig = bundle.get("signature", {})
    flag = "UNSIGNED (fallback, no signature fabricated)" if sig.get("unsigned") else "SIGNED via cosign"
    print(f"wrote {path} [{flag}]")


if __name__ == "__main__":
    main()
