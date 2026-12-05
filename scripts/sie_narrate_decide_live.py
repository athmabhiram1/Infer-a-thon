"""One live call each to narrate (chat_completions) and decide (/v1/decisions).

Fixed synthetic redacted input. Loads .env via project-side parsing into the
process environment (never printed). Prints sanitized results only.
Run: .venv\\Scripts\\python.exe scripts\\sie_narrate_decide_live.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v:
            os.environ.setdefault(k.strip(), v)


def main() -> int:
    _load_env()
    os.chdir(ROOT)
    from src.gate import decide, narrate
    from src.gate.sie_client import load_thresholds, make_client, wait_for_capacity

    rules = load_thresholds()
    rules.setdefault("demo", {})["provision_timeout_s"] = 420
    print("key_present:", bool(os.environ.get("SIE_API_KEY")))

    t = time.time()
    try:
        client = make_client("narrate")
        print("wait:", wait_for_capacity(client, rules, 420))
        n = narrate.narrate("block", ["secret"], {"route": "main", "file_count": 2},
                            client=client, rules=rules)
    except Exception as exc:
        n = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    print("narrate:", json.dumps(n, default=str)[:1200], f"({time.time() - t:.0f}s)")

    t = time.time()
    d = decide.decide_merge_ready(
        {"verdict": "allow", "route": "main", "reasons": ["clean"], "file_count": 2,
         "lines_changed": 14, "guard_label": "safe"}, rules=rules, timeout_s=420)
    print("decide:", json.dumps(d, default=str)[:1200], f"({time.time() - t:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
