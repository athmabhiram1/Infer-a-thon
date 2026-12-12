"""Regenerate the committed sample ledger + run evidence under fixtures/seed/.

Offline and SIE-free: every case in the golden corpus and PR fixtures goes through the
real ``build_verdict`` (offline guard stand-in, as in scripts/run_eval.py) and is written
with the real ledger writer; one SRE check is appended through the real SRE route; the
evidence comes from the same collector as ``make evidence``. No prewarm receipt exists
offline, so the evidence honestly carries ``warm_ms: null`` and verdict FAIL.

  python scripts/build_seed.py
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SEED = ROOT / "fixtures" / "seed"
LEDGER = SEED / "audit.sample.jsonl"
EVIDENCE = SEED / "evidence.sample.json"
NO_RECEIPT = "fixtures/seed/no-prewarm-receipt.json"  # deliberately absent
WEBHOOK = ROOT / "fixtures" / "webhooks" / "validating-deleted.yaml"


def write_ledger(path: Path) -> int:
    """Write verdict rows for every offline case, then one SRE check; return row count."""
    from scripts.run_eval import load_cases, run_offline
    from src.api.main import _append_ledger
    from src.sre import api as sre_api

    cases = load_cases()
    previous = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)  # the gate writer targets ledger/audit.jsonl relative to cwd
        try:
            for case in cases:
                res = run_offline(case["text"])
                _append_ledger({**res, "diff": case["text"], "latency_ms": round(res["_wall_ms"])})
            sre_api.AUDIT_LOG = Path("ledger/audit.jsonl")
            sre_api.check_sre(
                sre_api.SRECheckRequest(
                    webhook_yaml=WEBHOOK.read_text(encoding="utf-8"),
                    services_yaml="items: []",
                    endpointslices_yaml="items: []",
                ),
                sre_api.Response(),
            )
            built = Path("ledger") / "audit.jsonl"
            if path.exists():
                path.chmod(stat.S_IRUSR | stat.S_IWUSR)
            shutil.copyfile(built, path)
        finally:
            os.chdir(previous)
    return len(cases) + 1


def write_evidence(path: Path) -> dict:
    from src.ledger.live_evidence import collect_live_run_evidence

    for name in ("SIE_BASE_URL", "SIE_API_KEY"):
        os.environ.pop(name, None)  # keep the sample free of the builder's endpoint
    os.chdir(ROOT)
    evidence = collect_live_run_evidence(
        run_id="sample",
        worm_path=LEDGER.relative_to(ROOT).as_posix(),
        prewarm_path=NO_RECEIPT,
        prewarm_detail_path=NO_RECEIPT,
        manifest_path=NO_RECEIPT,
    )
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(evidence, f, indent=2, sort_keys=True)
        f.write("\n")
    return evidence


def main() -> None:
    SEED.mkdir(parents=True, exist_ok=True)
    rows = write_ledger(LEDGER)
    evidence = write_evidence(EVIDENCE)
    print(f"wrote {LEDGER.relative_to(ROOT)} ({rows} rows)")
    print(f"wrote {EVIDENCE.relative_to(ROOT)} [{evidence['verdict']}]")


if __name__ == "__main__":
    main()
