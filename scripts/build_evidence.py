"""Build decision or run evidence without manufacturing metering/warm-up data.

Examples:
  python scripts/build_evidence.py --decision-id ev_demo --verdict RED \\
      --reasons secret input_too_large --diff-file patch.diff
  python scripts/build_evidence.py --decision-id ev1 --verdict GREEN --diff "rename a"
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ledger.live_evidence import collect_live_run_evidence  # noqa: E402
from src.ledger.evidence import (  # noqa: E402
    build_run_evidence,
    pack,
    sign,
    validate_run_evidence,
    write_bundle,
)


def _load_sie_env() -> None:
    """Pick up only the SIE endpoint settings from .env (values are never printed)."""
    path = os.path.join(os.path.dirname(__file__), "..", ".env")
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                name, sep, value = raw.strip().partition("=")
                if sep and name.strip() in ("SIE_BASE_URL", "SIE_API_KEY") and value.strip():
                    os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))
    except OSError:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description="Build signed evidence bundle.")
    ap.add_argument("--decision-id", default="ev_demo")
    ap.add_argument("--verdict", default="RED",
                    choices=["GREEN", "YELLOW", "RED", "BLOCK", "PARK", "ALLOW"])
    ap.add_argument("--reasons", nargs="*", default=["manual-build"])
    ap.add_argument("--served-by", default=None)
    ap.add_argument(
        "--cost",
        type=float,
        default=None,
        help="observed USD cost; omit when provider cost is unknown",
    )
    ap.add_argument("--diff", default="")
    ap.add_argument("--diff-file", default=None)
    ap.add_argument("--parent", default=None,
                    help="parent evidence id (set on re-gates, omit for root verdicts)")
    ap.add_argument("--policy-hash", default=None)
    ap.add_argument("--run-id", default=None,
                    help="build the required run-level evidence document")
    ap.add_argument("--warm-ms", type=int, default=None,
                    help="measured prewarm duration; required for run evidence")
    ap.add_argument("--demo-action", action="append", default=[],
                    help="observed demo action; repeat once per case")
    ap.add_argument("--from-sources", action="store_true",
                    help="build run evidence from the real ledger + prewarm receipt "
                         "(default when --run-id is given without --warm-ms/--demo-action)")
    ap.add_argument("--prewarm", default="logs/prewarm.json", help="prewarm receipt path")
    ap.add_argument("--prewarm-detail", default="logs/prewarm_detail.json")
    ap.add_argument("--manifest", default="freezer/manifest.json")
    ap.add_argument("--verify", default=None,
                    help="validate a run-level evidence JSON and exit nonzero on failure")
    # Backwards compat with the pre-lane Makefile/script.
    ap.add_argument("--worm", default=None)
    ap.add_argument("--out", default="evidence")
    args = ap.parse_args()

    if args.verify:
        import json
        try:
            with open(args.verify, encoding="utf-8") as f:
                evidence = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"EVIDENCE FAIL: {exc}")
            raise SystemExit(1)
        is_valid = validate_run_evidence(evidence)
        print("EVIDENCE PASS" if is_valid else "EVIDENCE FAIL")
        raise SystemExit(0 if is_valid else 1)

    diff = args.diff
    if args.diff_file:
        with open(args.diff_file, encoding="utf-8", errors="replace") as f:
            diff = f.read()

    if args.run_id is not None and (
        args.from_sources or (args.warm_ms is None and not args.demo_action)
    ):
        _load_sie_env()
        # Same collector as GET /v1/evidence/run (real ledger + prewarm receipt).
        evidence = collect_live_run_evidence(
            run_id=args.run_id,
            worm_path=args.worm or "ledger/audit.jsonl",
            prewarm_path=args.prewarm,
            prewarm_detail_path=args.prewarm_detail,
            manifest_path=args.manifest,
        )
        if not evidence["demo"] and evidence.get("notes"):
            print(f"EVIDENCE SOURCE ERROR: {evidence['notes'][0]}")
            raise SystemExit(2)
        for note in evidence.get("notes", []):
            print(f"note: {note}")
        path = args.out if args.out.endswith(".json") else os.path.join(args.out, "evidence.json")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        import json
        with open(path, "w", encoding="utf-8") as f:
            json.dump(evidence, f, indent=2, sort_keys=True)
            f.write("\n")
        print(f"wrote {path} [{evidence['verdict']}]")
        if evidence["warm_ms"] is None:
            print(f"note: no valid prewarm receipt at {args.prewarm}; warm_ms is null so verdict is FAIL")
        raise SystemExit(0 if evidence["verdict"] == "PASS" else 1)
    if args.run_id is not None:
        if args.warm_ms is None:
            ap.error("--warm-ms is required for run evidence; do not invent a measurement")
        evidence = build_run_evidence(
            run_id=args.run_id,
            sie_server={"base_url": os.environ.get("SIE_BASE_URL"), "reachable": None},
            models=[],
            guards=[],
            metering_sample=None,
            worm_path=args.worm or "ledger/audit.jsonl",
            demo=[{"action": action} for action in args.demo_action],
            warm_ms=args.warm_ms,
        )
        out = args.out
        path = out if out.endswith(".json") else os.path.join(out, "evidence.json")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        import json
        with open(path, "w", encoding="utf-8") as f:
            json.dump(evidence, f, indent=2, sort_keys=True)
            f.write("\n")
        print(f"wrote {path} [{evidence['verdict']}]")
        return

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
