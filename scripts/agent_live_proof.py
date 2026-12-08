"""Live proof for the agent_loop sidecar against real SIE.

Runs /gate in-process on the demo diffs with BATONGATE_AGENT_LOOP=on, through
scripts/eval_harness.py (full artifact: report.md, report.json, per-case files).
Also saves, to runs/<UTC timestamp>/:
  <case>.json    full /gate response plus the agent_loop transcript
  summary.json   compact per-case summary and the kill-test result
and keeps the legacy runs/agent_<case>.json copies. Prints a "kill test" line:
whether the agent's tool order differs across cases (a fixed script would not).
Secrets are read from .env and never printed.

Usage (from the repo root):  python scripts/agent_live_proof.py [path/to/.env]
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import eval_harness  # noqa: E402
import prewarm  # noqa: E402

CASES = [
    ("green_16802", "demo/diffs/fastapi-16802-clean.diff", "GREEN"),
    ("red_11560", "demo/diffs/fastapi-11560-risky.diff", "RED"),
    ("cart", "demo/diffs/cart-change.diff", None),
    ("dependabot_16849", "demo/diffs/fastapi-16849-dependabot-trimmed.diff", None),
]


def tool_order(agent) -> list | None:
    """Ordered non-submit tool names from an agent_loop block, None if skipped."""
    if not isinstance(agent, dict) or "skipped" in agent:
        return None
    return [s.get("tool") for s in agent.get("trace", []) if s.get("tool") != "submit_verdict"]


def kill_test(orders: dict) -> dict:
    """Do tool orders differ across the cases that produced a trace?"""
    got = {k: v for k, v in orders.items() if v is not None}
    distinct = {tuple(v) for v in got.values()}
    return {"cases_with_trace": len(got), "distinct_orders": len(distinct),
            "orders_differ": len(got) >= 2 and len(distinct) > 1,
            "orders": {k: list(v) for k, v in got.items()}}


def main() -> int:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".env"
    prewarm.load_dotenv(env_path)
    if not os.environ.get("SIE_API_KEY"):
        print("SIE_API_KEY not set (looked in %s)" % env_path)
        return 2
    runs_dir = ROOT / "runs"
    cases = [(n, rel, exp) for n, rel, exp in CASES]
    run_dir, report = eval_harness.run_harness(
        out_root=runs_dir, offline=False, agent_loop="on", repeat=1, cases=cases)
    summary: dict[str, object] = {}
    orders: dict = {}
    failed = False
    for name, _rel, expected in cases:
        run = json.loads((run_dir / name / "run1.meta.json").read_text(encoding="utf-8"))
        text = (run_dir / name / "run1.response.json").read_text(encoding="utf-8")
        body = json.loads(text)
        (run_dir / f"{name}.json").write_text(text, encoding="utf-8")
        (runs_dir / f"agent_{name}.json").write_text(text, encoding="utf-8")
        agent = body.get("agent_loop")
        orders[name] = tool_order(agent)
        if isinstance(agent, dict) and "skipped" not in agent:
            agent_view = {
                "proposed": agent.get("agent_proposed"),
                "python": agent.get("python_computed"),
                "agreement": agent.get("agreement"),
                "tools": [s.get("tool") for s in agent.get("trace", [])],
                "latency_ms": agent.get("latency_ms"),
            }
        else:
            agent_view = agent
        if expected and run["verdict"] != expected:
            failed = True
        summary[name] = {
            "http": run["http"],
            "verdict": run["verdict"],
            "expected": expected,
            "seconds": round(run["latency_ms"] / 1000, 1),
            "agent_loop": agent_view,
        }
    kt = kill_test(orders)
    summary["kill_test"] = kt
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    print("saved: %s" % run_dir)
    print("KILL TEST: tool orders differ across cases = %s (%d distinct over %d traced cases)"
          % (kt["orders_differ"], kt["distinct_orders"], kt["cases_with_trace"]))
    return 1 if failed else 0
if __name__ == "__main__":
    raise SystemExit(main())
