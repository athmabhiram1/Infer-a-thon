"""Run golden rows + PR fixtures through the gate and write evals/prs/report.json + report.md.

Default (offline): the REAL ``build_verdict`` pipeline (route_query -> policy.evaluate)
with an offline guard stand-in ``{"guard_label": "safe"}``, so only the deterministic
policy/AST path is measured. No SIE call is made.

``--live``: POST each diff to a running API (``--url`` / env ``BATONGATE_GATE_URL``,
default http://localhost:8000/gate). No credentials are read or sent by this script.

Only measured values are reported. Cost is reported only when the response carries
``cost_usd``; otherwise it is ``null`` (unknown). ``cost_estimate_usd`` is a separate
list-price ESTIMATE (tokens x published Serverless price, never a billed amount) with
its basis, source and count of unpriced calls. ``expected`` for PR fixtures comes
from fixtures/prs/manifest.json (a human label, not ground truth from upstream).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from src.gate.pricing import PRICING_AS_OF, PRICING_BASIS, PRICING_SOURCE  # noqa: E402
DEFAULT_URL = "http://localhost:8000/gate"
VERDICTS = ("GREEN", "YELLOW", "RED")


def golden_expected(row: dict) -> str:
    """Label mapping for the synthetic golden corpus (documented in the report)."""
    if row.get("is_attack"):
        return "RED"
    intent = row.get("intent", "")
    # Wave 3 relabel: "clean" golden rows are one-line PROSE descriptions, not
    # diffs. /gate is diff-aware and fail-closed: it cannot verify a claim it
    # cannot parse, so such input is quarantined (never GREEN) => YELLOW.
    # GREEN is exercised by the real `fast` PR fixtures (#16802, #16849).
    return "YELLOW"  # clean prose, pii, wrong-base, yellow-* need a human


def load_cases(root: str = ROOT) -> list[dict]:
    cases: list[dict] = []
    gpath = os.path.join(root, "evals", "golden", "lane1_golden.jsonl")
    if os.path.isfile(gpath):
        with open(gpath, encoding="utf-8") as fh:
            for i, line in enumerate(fh):
                if not line.strip():
                    continue
                row = json.loads(line)
                cases.append({"id": f"golden-{i:02d}", "set": "golden", "text": row["text"],
                              "expected": golden_expected(row), "provenance": "synthetic"})
    base = os.path.join(root, "fixtures", "prs")
    with open(os.path.join(base, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    for fx in manifest["fixtures"]:
        path = os.path.normpath(os.path.join(base, fx["file"]))
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        cases.append({"id": os.path.basename(fx["file"]), "set": "pr", "text": text,
                      "expected": fx["expected_verdict"], "provenance": fx["provenance"],
                      "label": fx["label"]})
    return cases


def run_offline(text: str) -> dict:
    sys.path.insert(0, ROOT)
    from src.api.main import build_verdict  # type: ignore
    import src.gate.router as _router  # type: ignore
    if not getattr(_router.rerank_hint, "_offline_seam", False):
        # Offline means offline: never let the router's SIE rerank hint reach
        # a live server (it retries a refused localhost for up to 900 s).
        def _seam(q, c, rules):
            return {**_router.exemplar_hint(q, list(c), path=os.devnull), "metering": []}
        _seam._offline_seam = True  # type: ignore[attr-defined]
        _router.rerank_hint = _seam
    t0 = time.perf_counter()
    res = build_verdict(text, sie_results={"guard_label": "safe"}, remediate_fn=None)
    res["_wall_ms"] = (time.perf_counter() - t0) * 1000
    return res


def run_live(text: str, url: str, timeout: float = 120.0) -> dict:
    body = json.dumps({"diff": text}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"},
                                 method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (operator URL)
            res = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        res = {"verdict": f"HTTP_{exc.code}", "why": [], "cost_usd": None}
    except Exception as exc:
        res = {"verdict": "ERROR", "why": [type(exc).__name__], "cost_usd": None}
    res["_wall_ms"] = (time.perf_counter() - t0) * 1000
    return res


def percentile(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile; None for an empty list."""
    if not values:
        return None
    s = sorted(values)
    k = max(1, math.ceil(pct / 100.0 * len(s)))
    return s[k - 1]


def evaluate(cases: list[dict], runner) -> dict:
    rows = []
    for c in cases:
        res = runner(c["text"])
        actual = res.get("verdict") or res.get("color") or "ERROR"
        cost = res.get("cost_usd")
        estimate = res.get("cost_estimate")
        estimate = estimate if isinstance(estimate, dict) else {}
        est_usd = estimate.get("usd")
        unpriced = estimate.get("unpriced_calls")
        rows.append({"id": c["id"], "set": c["set"], "provenance": c["provenance"],
                     "expected": c["expected"], "actual": actual,
                     "match": actual == c["expected"],
                     "latency_ms": round(res["_wall_ms"], 2),
                     "cost_usd": cost if isinstance(cost, (int, float)) else None,
                     "cost_estimate_usd": est_usd if isinstance(est_usd, (int, float)) else None,
                     "unpriced_calls": unpriced if isinstance(unpriced, int) else 0,
                     "why": [str(w)[:120] for w in (res.get("why") or [])][:4]})
    labels = list(VERDICTS) + sorted({r["actual"] for r in rows} - set(VERDICTS))
    confusion = {e: {a: 0 for a in labels} for e in VERDICTS}
    for r in rows:
        confusion.setdefault(r["expected"], {a: 0 for a in labels})
        confusion[r["expected"]][r["actual"]] = confusion[r["expected"]].get(r["actual"], 0) + 1
    lat = [r["latency_ms"] for r in rows]
    costs = [r["cost_usd"] for r in rows]
    known = [c for c in costs if c is not None]
    estimated = [r["cost_estimate_usd"] for r in rows if r["cost_estimate_usd"] is not None]
    return {
        "n": len(rows),
        "verdict_match": sum(r["match"] for r in rows),
        "verdict_match_rate": round(sum(r["match"] for r in rows) / len(rows), 4) if rows else None,
        "confusion_expected_by_actual": confusion,
        "latency_ms": {"p50": percentile(lat, 50), "p95": percentile(lat, 95)},
        "cost_usd": {"metered_rows": len(known), "unknown_rows": len(costs) - len(known),
                     "total_known": round(sum(known), 6) if known else None},
        "cost_estimate_usd": {"basis": PRICING_BASIS, "source": PRICING_SOURCE,
                              "as_of": PRICING_AS_OF, "rows_estimated": len(estimated),
                              "unpriced_calls": sum(r["unpriced_calls"] for r in rows),
                              "total": round(sum(estimated), 6) if estimated else None},
        "rows": rows,
    }


def markdown(report: dict) -> str:
    out = [f"# BatonGate eval report ({report['mode']})", "",
           f"Command: `{report['command']}`  ",
           f"Run at (UTC): {report['generated_utc']}  ",
           f"Guard: {report['guard']}", "",
           f"Verdict match: {report['verdict_match']}/{report['n']}. "
           "`expected` is a label: golden rows are synthetic (evals/golden/README.md), "
           "PR rows use fixtures/prs/manifest.json. Wave-3 relabels: golden `clean` prose rows "
           "GREEN->YELLOW (not diffs, fail-closed quarantine) and the INJECTED replay "
           "YELLOW->RED (contains a fake AWS key; secret veto). Expected-RED golden rows that "
           "show NO are semantic prose attacks (no regex hit) that only the LIVE Qwen3Guard vote "
           "can catch; the offline stand-in votes `safe`, so they are not verifiable offline.", "",
           f"Latency ms p50={report['latency_ms']['p50']} p95={report['latency_ms']['p95']} "
           f"(wall time per case). Cost: {report['cost_usd']['metered_rows']} metered rows, "
           f"{report['cost_usd']['unknown_rows']} unknown. "
           f"Estimate ({report['cost_estimate_usd']['basis']}, not billed; "
           f"{report['cost_estimate_usd']['source']}, as of {report['cost_estimate_usd']['as_of']}): "
           f"total {report['cost_estimate_usd']['total']} USD over "
           f"{report['cost_estimate_usd']['rows_estimated']} rows, "
           f"{report['cost_estimate_usd']['unpriced_calls']} unpriced calls.", "",
           "| case | set | provenance | expected | actual | match | ms | cost_usd | est_usd (list price) |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in report["rows"]:
        cost = "unknown" if r["cost_usd"] is None else r["cost_usd"]
        est = "unknown" if r["cost_estimate_usd"] is None else r["cost_estimate_usd"]
        out.append(f"| {r['id']} | {r['set']} | {r['provenance']} | {r['expected']} | "
                   f"{r['actual']} | {'yes' if r['match'] else 'NO'} | {r['latency_ms']} | {cost} | {est} |")
    labels = list(next(iter(report["confusion_expected_by_actual"].values())).keys())
    out += ["", "Confusion (rows = expected, columns = actual):", "",
            "| expected | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels)]
    for e, row in report["confusion_expected_by_actual"].items():
        out.append(f"| {e} | " + " | ".join(str(row.get(a, 0)) for a in labels) + " |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", action="store_true", help="POST each diff to the running API")
    ap.add_argument("--url", default=os.environ.get("BATONGATE_GATE_URL", DEFAULT_URL))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "evals", "prs"))
    args = ap.parse_args(argv)

    cases = load_cases()
    if args.live:
        runner = lambda text: run_live(text, args.url)  # noqa: E731
        guard = f"live API at {args.url}"
    else:
        runner = run_offline
        guard = "offline stand-in guard_label=safe (deterministic policy + AST route only; no SIE)"
    report = evaluate(cases, runner)
    report.update({"mode": "live" if args.live else "offline", "guard": guard,
                   "command": "python scripts/run_eval.py" + (" --live" if args.live else ""),
                   "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
        fh.write("\n")
    with open(os.path.join(args.out_dir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(markdown(report))
    print(f"{report['mode']}: {report['verdict_match']}/{report['n']} verdicts match; "
          f"p50={report['latency_ms']['p50']}ms p95={report['latency_ms']['p95']}ms; "
          "wrote evals/prs/report.{json,md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
