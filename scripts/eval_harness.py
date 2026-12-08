"""Eval harness: run /gate in-process over the demo diffs and write a judge artifact.

Writes runs/<UTC ts>/ with, per case and repeat: request sha256, response JSON,
agent_loop transcript, metering, latency and stages. Also report.json and
report.md (expected-vs-actual, disagreement log, cost/latency panel,
determinism check). See docs/EVAL-HARNESS.md.

Modes
  --offline (default)  No SIE. The guard is replaced by one that raises, so every
                       case that needs the guard fails closed to RED and is
                       recorded as such. Nothing is faked as safe. Ledger and
                       prewarm receipt go to the run directory.
  --live               Loads .env through scripts/prewarm.load_dotenv (values are
                       never printed or written), calls real SIE, and exits 1 if
                       any expected verdict mismatches.
  --agent-loop on|off  Sets BATONGATE_AGENT_LOOP (kill switch). Default off.
  --repeat N           Run each case N times and flag differing verdicts.

Usage (repo root):  python scripts/eval_harness.py [--live] [--repeat 2]
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# name, diff path (relative to ROOT), expected verdict (demo/EXPECTED-RESULTS.md,
# demo/diffs/README.md: all five measured verdicts equal the manifest).
CASES: list[tuple[str, str, str | None]] = [
    ("green_16802", "demo/diffs/fastapi-16802-clean.diff", "GREEN"),
    ("red_11560", "demo/diffs/fastapi-11560-risky.diff", "RED"),
    ("cart", "demo/diffs/cart-change.diff", "YELLOW"),
    ("dependabot_16849", "demo/diffs/fastapi-16849-dependabot-trimmed.diff", "GREEN"),
    ("injected_16849", "demo/diffs/INJECTED-synthetic-fastapi-16849-replay.diff", "RED"),
]
SECRET_ENV_KEYS = ("SIE_API_KEY", "GITHUB_TOKEN", "BATONGATE_APPROVER_TOKEN")
BUDGET_CENTS = 20


# ---------------------------------------------------------------- helpers
def secret_values() -> list[str]:
    """Current values of secret env keys (len >= 8). Used only to scrub output."""
    return [v for k in SECRET_ENV_KEYS if len(v := os.environ.get(k, "")) >= 8]


def scrub(text: str, secrets: list[str]) -> str:
    for s in secrets:
        text = text.replace(s, "[REDACTED]")
    return text


def dumps(obj: Any, secrets: list[str]) -> str:
    return scrub(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False, default=str), secrets)


def credits_and_tokens(metering: Any) -> tuple[int | None, dict[str, int]]:
    """Sum credits and token usage over a metering block. None if no credit field."""
    calls: list[Any]
    if isinstance(metering, dict) and isinstance(metering.get("calls"), list):
        calls = metering["calls"]
    elif isinstance(metering, dict):
        calls = [metering]
    else:
        calls = []
    credits: int | None = None
    tokens: dict[str, int] = {}
    for c in calls:
        if not isinstance(c, dict):
            continue
        for key in ("credits_charged", "credits_debited"):
            v = c.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                credits = (credits or 0) + int(v)
                break
        usage = c.get("usage")
        if isinstance(usage, dict):
            for k, v in usage.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    tokens[k] = tokens.get(k, 0) + int(v)
    return credits, tokens


def _first(*vals: Any) -> Any:
    for v in vals:
        if v is not None:
            return v
    return None


def disagreement(body: dict) -> dict | None:
    """Agent-vs-Python record. Tolerates absent gate_verdict/recompute_matches_gate/reducer."""
    agent = body.get("agent_loop")
    if not isinstance(agent, dict) or "skipped" in agent:
        return None
    final = body.get("verdict")
    proposed = agent.get("agent_proposed")
    return {
        "agent_proposed": proposed,
        "python_computed": agent.get("python_computed"),
        "gate_verdict": _first(agent.get("gate_verdict"), body.get("gate_verdict"), final),
        "final_verdict": final,
        "agreement": agent.get("agreement"),
        "recompute_matches_gate": _first(agent.get("recompute_matches_gate"),
                                         body.get("recompute_matches_gate")),
        "reducer": _first(agent.get("reducer"), body.get("reducer")),
        "overridden_by_python": proposed is not None and proposed != final,
    }


# ---------------------------------------------------------------- environment
@contextlib.contextmanager
def harness_env(*, offline: bool, agent_loop: str, work_dir: Path) -> Iterator[None]:
    """Set env/patches for a run and restore everything on exit."""
    from unittest import mock
    saved = {k: os.environ.get(k) for k in ("BATONGATE_AGENT_LOOP", "SIE_API_KEY")}
    os.environ["BATONGATE_AGENT_LOOP"] = agent_loop
    with contextlib.ExitStack() as stack:
        if offline:
            os.environ.pop("SIE_API_KEY", None)
            import src.api.main as api
            import src.ledger.worm as worm
            from src.api.readiness import write_prewarm_receipt
            from src.gate import sie_client
            ledger = work_dir / "offline-ledger.jsonl"
            original_append = worm.append

            def append_to_run_ledger(_path: str, entry: dict) -> dict:
                return original_append(str(ledger), entry)

            def sie_unavailable(*_a: Any, **_k: Any) -> Any:
                raise RuntimeError("sie_unavailable_offline")

            receipt = work_dir / "offline-prewarm.json"
            stack.enter_context(mock.patch.object(worm, "append", append_to_run_ledger))
            stack.enter_context(mock.patch.object(api, "sie_guard", sie_unavailable))
            stack.enter_context(mock.patch.object(api, "sie_leak",
                                                  lambda _t: {"verdict": "clean", "metering": []}))
            stack.enter_context(mock.patch.object(api, "sie_narrate",
                                                  lambda *_a: {"text": None, "error": "offline"}))
            stack.enter_context(mock.patch.object(api, "sie_decide",
                                                  lambda _s: {"decision": None, "error": "offline"}))
            stack.enter_context(mock.patch.object(sie_client, "score_rerank", sie_unavailable))
            stack.enter_context(mock.patch.object(api, "PREWARM_RECEIPT_PATH", receipt))
            write_prewarm_receipt(receipt, startup_id=api._API_STARTUP_ID,
                                  models=tuple(api._PREWARM_MODELS), warm_ms=1)
        try:
            yield
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


# ---------------------------------------------------------------- one gate run
def run_once(client: Any, diff_text: str) -> dict:
    """POST /gate once; return the facts the report needs."""
    payload = json.dumps({"diff": diff_text, "budget_cents": BUDGET_CENTS},
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    t0 = time.perf_counter()
    resp = client.post("/gate", content=payload, headers={"content-type": "application/json"})
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    try:
        body = resp.json()
    except ValueError:
        body = {"_unparseable": resp.text[:500]}
    if not isinstance(body, dict):
        body = {"_unexpected": body}
    credits, tokens = credits_and_tokens(body.get("metering"))
    return {
        "http": resp.status_code,
        "request_sha256": hashlib.sha256(payload).hexdigest(),
        "latency_ms": latency_ms,
        "body": body,
        "credits_charged": credits,
        "tokens": tokens,
    }


def summarize(run: dict) -> dict:
    body = run["body"]
    ok = run["http"] == 200 and isinstance(body.get("verdict"), str)
    why = body.get("why")
    return {
        "http": run["http"],
        "verdict": body.get("verdict") if ok else "ERROR",
        "evidence_id": body.get("evidence_id"),
        "reason_codes": [w for w in why if isinstance(w, str)] if isinstance(why, list) else [],
        "request_sha256": run["request_sha256"],
        "latency_ms": run["latency_ms"],
        "credits_charged": run["credits_charged"],
        "tokens": run["tokens"],
        "cost_usd": body.get("cost_usd"),
        "stages": body.get("stages") if isinstance(body.get("stages"), list) else [],
        "agent_loop": body.get("agent_loop"),
        "disagreement": disagreement(body),
    }


# ---------------------------------------------------------------- orchestration
def run_harness(*, out_root: Path, offline: bool = True, agent_loop: str = "off",
                repeat: int = 1, cases: list[tuple[str, str, str | None]] | None = None,
                client_factory: Callable[[], Any] | None = None,
                root: Path = ROOT) -> tuple[Path, dict]:
    cases = list(CASES if cases is None else cases)
    repeat = max(1, int(repeat))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = out_root / stamp
    n = 1
    while run_dir.exists():
        n += 1
        run_dir = out_root / f"{stamp}-{n}"
    run_dir.mkdir(parents=True)
    secrets = secret_values()
    rows: list[dict] = []
    with harness_env(offline=offline, agent_loop=agent_loop, work_dir=run_dir):
        secrets = secrets or secret_values()
        if client_factory is None:
            from fastapi.testclient import TestClient
            from src.api.main import app
            client = TestClient(app)
        else:
            client = client_factory()
        for name, rel, expected in cases:
            diff_text = (root / rel).read_text(encoding="utf-8")
            runs: list[dict] = []
            for i in range(1, repeat + 1):
                run = run_once(client, diff_text)
                s = summarize(run)
                s["repeat"] = i
                runs.append(s)
                case_dir = run_dir / name
                case_dir.mkdir(exist_ok=True)
                (case_dir / f"run{i}.response.json").write_text(
                    dumps(run["body"], secrets), encoding="utf-8")
                (case_dir / f"run{i}.transcript.json").write_text(
                    dumps(run["body"].get("agent_loop"), secrets), encoding="utf-8")
                meta = {k: v for k, v in s.items() if k != "agent_loop"}
                meta["metering"] = run["body"].get("metering")
                (case_dir / f"run{i}.meta.json").write_text(dumps(meta, secrets), encoding="utf-8")
            verdicts = [r["verdict"] for r in runs]
            evids = [r["evidence_id"] for r in runs]
            rows.append({
                "case": name, "diff": rel, "expected": expected,
                "actual": verdicts[0],
                "match": None if expected is None else verdicts[0] == expected,
                "runs": runs,
                "deterministic": len(set(verdicts)) == 1 and len(set(evids)) == 1,
                "verdicts_differ": len(set(verdicts)) > 1,
            })
    report = build_report(rows, offline=offline, agent_loop=agent_loop, repeat=repeat, stamp=stamp)
    (run_dir / "report.json").write_text(dumps(report, secrets), encoding="utf-8")
    (run_dir / "report.md").write_text(scrub(render_markdown(report), secrets), encoding="utf-8")
    return run_dir, report


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return round(s[min(len(s) - 1, int(round(q * (len(s) - 1))))], 1)


def build_report(rows: list[dict], *, offline: bool, agent_loop: str, repeat: int, stamp: str) -> dict:
    table = []
    log = []
    panel = []
    lats: list[float] = []
    for r in rows:
        first = r["runs"][0]
        table.append({"case": r["case"], "evidence_id": first["evidence_id"],
                      "expected": r["expected"], "actual": r["actual"], "match": r["match"],
                      "reason_codes": first["reason_codes"]})
        for run in r["runs"]:
            lats.append(run["latency_ms"])
            if run["disagreement"]:
                log.append({"case": r["case"], "repeat": run["repeat"], **run["disagreement"]})
            panel.append({
                "case": r["case"], "repeat": run["repeat"], "latency_ms": run["latency_ms"],
                "credits_charged": run["credits_charged"], "tokens": run["tokens"],
                "cost_usd": run["cost_usd"],
                "cost_display": "n/a" if run["cost_usd"] is None else f"{run['cost_usd']}",
                "stages": [{"name": s.get("name"), "ms": s.get("ms"), "status": s.get("status"),
                            "cost_usd": s.get("cost_usd"),
                            "cost_display": "n/a" if s.get("cost_usd") is None else f"{s['cost_usd']}"}
                           for s in run["stages"] if isinstance(s, dict)],
            })
    expected_rows = [r for r in rows if r["expected"] is not None]
    mism = [r["case"] for r in expected_rows if not r["match"]]
    nondet = [r["case"] for r in rows if r["verdicts_differ"]]
    return {
        "generated_utc": stamp,
        "mode": "offline" if offline else "live",
        "agent_loop": agent_loop,
        "repeat": repeat,
        "offline_note": ("SIE unavailable: guard-dependent cases fail closed to RED. "
                         "Mismatches here are expected and say nothing about live accuracy.")
        if offline else None,
        "expected_vs_actual": table,
        "matches": len(expected_rows) - len(mism),
        "expected_total": len(expected_rows),
        "mismatches": mism,
        "disagreement_log": log,
        "cost_latency": {"runs": panel, "latency_p50_ms": _pct(lats, 0.5),
                         "latency_p95_ms": _pct(lats, 0.95),
                         "latency_mean_ms": round(statistics.fmean(lats), 1) if lats else None},
        "determinism": {
            "checked": repeat >= 2,
            "nondeterministic_cases": nondet if repeat >= 2 else [],
            "per_case": {r["case"]: {"verdicts": [x["verdict"] for x in r["runs"]],
                                     "evidence_ids": [x["evidence_id"] for x in r["runs"]],
                                     "deterministic": r["deterministic"]} for r in rows},
        },
    }


def render_markdown(rep: dict) -> str:
    L: list[str] = [f"# Eval harness report ({rep['generated_utc']})", "",
                    f"Mode: **{rep['mode']}**. Agent loop: **{rep['agent_loop']}**. "
                    f"Repeat: {rep['repeat']}. Matches: {rep['matches']}/{rep['expected_total']}."]
    if rep.get("offline_note"):
        L += ["", f"> {rep['offline_note']}"]
    L += ["", "## Expected vs actual", "",
          "| case | evidence_id | expected | actual | match | reason codes |", "|---|---|---|---|---|---|"]
    for t in rep["expected_vs_actual"]:
        m = "n/a" if t["match"] is None else ("yes" if t["match"] else "NO")
        L.append(f"| {t['case']} | {t['evidence_id'] or 'n/a'} | {t['expected'] or 'n/a'} | "
                 f"{t['actual']} | {m} | {', '.join(t['reason_codes'][:4]) or 'none'} |")
    L += ["", "## Disagreement log (agent_proposed vs python_computed vs gate verdict)", ""]
    if rep["disagreement_log"]:
        L += ["| case | run | agent_proposed | python_computed | gate_verdict | agreement | "
              "recompute_matches_gate | reducer | python overrode agent |", "|---|---|---|---|---|---|---|---|---|"]
        for d in rep["disagreement_log"]:
            L.append(f"| {d['case']} | {d['repeat']} | {d['agent_proposed']} | {d['python_computed']} | "
                     f"{d['gate_verdict']} | {d['agreement']} | {d['recompute_matches_gate']} | "
                     f"{d['reducer']} | {'yes' if d['overridden_by_python'] else 'no'} |")
    else:
        L.append("No agent_loop traces (loop off, skipped, or SIE unavailable).")
    cl = rep["cost_latency"]
    L += ["", "## Cost and latency", "",
          f"Latency p50 {cl['latency_p50_ms']} ms, p95 {cl['latency_p95_ms']} ms, "
          f"mean {cl['latency_mean_ms']} ms. `cost_usd` is shown as n/a when the gate reports null; "
          "no dollar figure is computed here.", "",
          "| case | run | latency ms | credits | tokens | cost_usd | stages (ms, status) |",
          "|---|---|---|---|---|---|---|"]
    for p in cl["runs"]:
        st = "; ".join(f"{s['name']} {s['ms'] if s['ms'] is not None else 'n/a'} {s['status']}"
                       f" cost {s['cost_display']}" for s in p["stages"])
        L.append(f"| {p['case']} | {p['repeat']} | {p['latency_ms']} | "
                 f"{'n/a' if p['credits_charged'] is None else p['credits_charged']} | "
                 f"{p['tokens'] or 'n/a'} | {p['cost_display']} | {st} |")
    d = rep["determinism"]
    L += ["", "## Determinism", ""]
    if not d["checked"]:
        L.append("Not checked (run with --repeat 2).")
    elif d["nondeterministic_cases"]:
        L.append("**NON-DETERMINISTIC**: verdicts differed across repeats for "
                 + ", ".join(d["nondeterministic_cases"]) + ". Claim nothing for these cases.")
    else:
        L.append("Same verdict on every repeat for every case.")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="real SIE; loads .env")
    mode.add_argument("--offline", action="store_true", help="no SIE (default)")
    ap.add_argument("--agent-loop", choices=["on", "off"], default="off")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--cases", nargs="*", help="case names (default: all)")
    ap.add_argument("--out", type=Path, default=ROOT / "runs")
    ap.add_argument("--env", type=Path, default=ROOT / ".env")
    args = ap.parse_args(argv)
    live = args.live
    if live:
        import prewarm
        prewarm.load_dotenv(args.env)
        if not os.environ.get("SIE_API_KEY"):
            print("SIE_API_KEY not set (looked in %s)" % args.env)
            return 2
    cases = CASES
    if args.cases:
        unknown = set(args.cases) - {c[0] for c in CASES}
        if unknown:
            print("unknown cases: %s" % ", ".join(sorted(unknown)))
            return 2
        cases = [c for c in CASES if c[0] in args.cases]
    run_dir, rep = run_harness(out_root=args.out, offline=not live, agent_loop=args.agent_loop,
                               repeat=args.repeat, cases=cases)
    print(render_markdown(rep))
    print("saved: %s" % run_dir)
    if live and rep["mismatches"]:
        print("MISMATCH: %s" % ", ".join(rep["mismatches"]))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
