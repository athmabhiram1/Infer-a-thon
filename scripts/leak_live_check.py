"""Live M2 leak scan through project code: real BAAI/bge-m3 encode via SIE.

Loads .env itself (never prints it). Runs the semantic path only on the
non-verbatim cases in evals/leak/cases.jsonl and prints verdict + scores.
Exit 0 iff every case matches its expected verdict.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> int:
    _load_dotenv(ROOT / ".env")
    os.chdir(ROOT)
    key = os.environ.get("SIE_API_KEY", "")
    if not key and not os.environ.get("SIE_BASE_URL"):
        print("SKIP: no SIE_API_KEY or SIE_BASE_URL configured")
        return 2
    try:
        from src.freezer.leak import leak_scan, load_eval_set
        from src.gate.sie_client import make_client
        client = make_client("embed")
    except Exception as exc:
        print(f"FAIL: cannot build SIE embed client: {type(exc).__name__}")
        return 1
    eval_set = load_eval_set()
    cases = [json.loads(l) for l in (ROOT / "evals/leak/cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ok = True
    for case in cases:
        r = leak_scan(case["patch"], eval_set, client=client)
        match = r["verdict"] == case.get("live_expect", case["expect"])
        ok &= match
        print(f"{'OK  ' if match else 'DIFF'} {case['id']}: verdict={r['verdict']} "
              f"score={r['leak_score']} reason={r.get('reason')} metering={json.dumps(r['metering'])[:160]}")
        if r.get("reason") == "leak_scan_error":
            detail = (r["evidence"][-1].get("detail") or "").replace(key, "[REDACTED]") if key else ""
            print(f"     error: {detail[:160]}")
    print("LIVE LEAK CHECK " + ("PASS" if ok else "MISMATCH"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
