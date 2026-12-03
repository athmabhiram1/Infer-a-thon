"""Verify metering ledger. Exit 0 iff every line is exactly metered.

Each line of logs/ledger.jsonl must carry:
  served_by in (local, remote, null), cost_usd number, latency_ms number.
Prints `METERING EXACT: N/N` (good/total). Offline, no SIE.
"""
from __future__ import annotations

import json
import sys

ALLOWED_SERVED_BY = {"local", "remote", None}


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_entry(obj: object) -> str | None:
    """Return None if the entry is exactly metered, else a reason string."""
    if not isinstance(obj, dict):
        return "not-a-json-object"
    if "served_by" not in obj:
        return "missing served_by"
    if obj["served_by"] not in ALLOWED_SERVED_BY:
        return f"bad served_by: {obj['served_by']!r}"
    if "cost_usd" not in obj:
        return "missing cost_usd"
    if not _is_number(obj["cost_usd"]):
        return f"bad cost_usd: {obj['cost_usd']!r}"
    if "latency_ms" not in obj:
        return "missing latency_ms"
    if not _is_number(obj["latency_ms"]):
        return f"bad latency_ms: {obj['latency_ms']!r}"
    return None


def verify(path: str) -> tuple[int, int, list[str]]:
    """Return (good, total, bad_lines). Missing file -> (0, 0, [reason])."""
    bad: list[str] = []
    total = 0
    try:
        with open(path) as f:
            lines = f.readlines()
    except FileNotFoundError:
        return 0, 0, [f"{path}: file not found"]
    for i, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        total += 1
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            bad.append(f"line {i}: invalid json ({e})")
            continue
        reason = check_entry(obj)
        if reason is not None:
            bad.append(f"line {i}: {reason}")
    return total - len(bad), total, bad


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "logs/ledger.jsonl"
    good, total, bad = verify(path)
    print(f"METERING EXACT: {good}/{total}")
    if bad:
        for b in bad:
            print(b)
    sys.exit(0 if total > 0 and good == total else 1)


if __name__ == "__main__":
    main()
