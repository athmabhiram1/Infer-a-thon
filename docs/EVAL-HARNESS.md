# Eval harness

`scripts/eval_harness.py` runs `POST /gate` in-process (FastAPI `TestClient` on `src.api.main.app`) over the demo diffs and writes a judge artifact to `runs/<UTC ts>/`. `runs/` is git-ignored.

```powershell
python scripts\eval_harness.py                       # offline, no SIE, no credits
python scripts\eval_harness.py --live --repeat 2     # real SIE, loads .env, ~2x the credits
python scripts\eval_harness.py --live --agent-loop on
python scripts\eval_harness.py --cases green_16802 injected_16849
```

## Flags

| Flag | Meaning |
|---|---|
| `--offline` (default) | SIE is unavailable. The guard and rerank calls raise, so guard-dependent cases fail closed. Leak, narrate and decide return "offline". The ledger and prewarm receipt go to the run directory, never to `ledger/audit.jsonl`. `SIE_API_KEY` is removed from the environment for the run and restored after. |
| `--live` | Loads `.env` through `scripts/prewarm.load_dotenv` (values are never printed or written), calls real SIE, appends to the real ledger like any `/gate` call. Exit 1 if any expected verdict mismatches, 2 if no `SIE_API_KEY`. |
| `--agent-loop on\|off` | Sets `BATONGATE_AGENT_LOOP` (kill switch). Default `off`. |
| `--repeat N` | Runs each case N times and flags cases whose verdicts (or evidence ids) differ. |
| `--cases a b` | Subset by case name. |
| `--out DIR` | Output root (default `runs/`). |

## Cases and expectations

Source: `demo/EXPECTED-RESULTS.md` and `demo/diffs/README.md` (measured 2026-12-06/07).

| Case | Diff | Expected |
|---|---|---|
| `green_16802` | `fastapi-16802-clean.diff` | GREEN |
| `red_11560` | `fastapi-11560-risky.diff` | RED |
| `cart` | `cart-change.diff` | YELLOW |
| `dependabot_16849` | `fastapi-16849-dependabot-trimmed.diff` | GREEN |
| `injected_16849` | `INJECTED-synthetic-...-replay.diff` | RED (deterministic secret veto) |

## Output

```
runs/<ts>/
  report.json, report.md
  <case>/run<N>.response.json    full /gate response
  <case>/run<N>.transcript.json  agent_loop block (null if the loop is off)
  <case>/run<N>.meta.json        request_sha256, latency_ms, credits_charged, tokens, metering, stages, reason codes
```

`request_sha256` is the hash of the exact request bytes (`{"diff", "budget_cents": 20}`, sorted keys, compact).

`report.md` has: expected-vs-actual (evidence_id, expected, actual, match, reason codes), a disagreement log (`agent_proposed`, `python_computed`, `gate_verdict`, `recompute_matches_gate`, `reducer`, and whether Python overrode the agent), a cost and latency panel from `stages[]`, and a determinism section.

## Honesty rules

- `cost_usd` null is shown as `n/a`. No dollar figure is computed.
- `credits_charged` is the sum of `credits_debited`/`credits_charged` over `metering` calls; `n/a` if the response has none. Tokens come from `usage` in those calls when present.
- `gate_verdict`, `recompute_matches_gate`, `reducer` are read from the agent block or the response if present, otherwise shown as `None`.
- Offline mismatches say nothing about live accuracy. An offline GREEN case is expected to come back RED (fail closed).
- Same case, different verdict across `--repeat` runs: flagged `NON-DETERMINISTIC`; claim nothing for that case.
- Output is scrubbed of the values of `SIE_API_KEY`, `GITHUB_TOKEN` and `BATONGATE_APPROVER_TOKEN` before writing.

`scripts/agent_live_proof.py` runs the same harness live with the loop on and adds its kill-test summary.
