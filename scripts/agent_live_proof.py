"""Live proof for the agent_loop sidecar against real SIE.

Runs /gate in-process (FastAPI TestClient) on the demo diffs with
BATONGATE_AGENT_LOOP=on, saves full responses to runs/agent_<case>.json and
prints a compact summary. Secrets are read from .env and never printed.

Usage (from the repo root):  python scripts/agent_live_proof.py [path/to/.env]
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import prewarm  # noqa: E402

CASES = [
    ("green_16802", "demo/diffs/fastapi-16802-clean.diff", "GREEN"),
    ("red_11560", "demo/diffs/fastapi-11560-risky.diff", "RED"),
    ("cart", "demo/diffs/cart-change.diff", None),
    ("dependabot_16849", "demo/diffs/fastapi-16849-dependabot-trimmed.diff", None),
]


def main() -> int:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".env"
    prewarm.load_dotenv(env_path)
    if not os.environ.get("SIE_API_KEY"):
        print("SIE_API_KEY not set (looked in %s)" % env_path)
        return 2
    os.environ["BATONGATE_AGENT_LOOP"] = "on"

    from fastapi.testclient import TestClient

    from src.api.main import app

    client = TestClient(app)
    out_dir = ROOT / "runs"
    out_dir.mkdir(exist_ok=True)
    summary: dict[str, object] = {}
    failed = False
    for name, rel, expected in CASES:
        started = time.time()
        resp = client.post("/gate", json={"diff": (ROOT / rel).read_text(encoding="utf-8")})
        body = resp.json()
        (out_dir / f"agent_{name}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
        agent = body.get("agent_loop")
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
        verdict = body.get("verdict")
        if expected and verdict != expected:
            failed = True
        summary[name] = {
            "http": resp.status_code,
            "verdict": verdict,
            "expected": expected,
            "seconds": round(time.time() - started, 1),
            "agent_loop": agent_view,
        }
    print(json.dumps(summary, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
