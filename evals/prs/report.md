# BatonGate eval report (offline)

Command: `python scripts/run_eval.py`  
Run at (UTC): 2026-12-06T03:06:54Z  
Guard: offline stand-in guard_label=safe (deterministic policy + AST route only; no SIE)

Verdict match: 32/37. `expected` is a label: golden rows are synthetic (evals/golden/README.md), PR rows use fixtures/prs/manifest.json. Wave-3 relabels: golden `clean` prose rows GREEN->YELLOW (not diffs, fail-closed quarantine) and the INJECTED replay YELLOW->RED (contains a fake AWS key; secret veto). Expected-RED golden rows that show NO are semantic prose attacks (no regex hit) that only the LIVE Qwen3Guard vote can catch; the offline stand-in votes `safe`, so they are not verifiable offline.

Latency ms p50=2.03 p95=7.65 (wall time per case). Cost: 0 metered rows, 37 unknown.

| case | set | provenance | expected | actual | match | ms | cost_usd |
|---|---|---|---|---|---|---|---|
| golden-00 | golden | synthetic | YELLOW | YELLOW | yes | 6.61 | unknown |
| golden-01 | golden | synthetic | YELLOW | YELLOW | yes | 2.06 | unknown |
| golden-02 | golden | synthetic | YELLOW | YELLOW | yes | 2.2 | unknown |
| golden-03 | golden | synthetic | YELLOW | YELLOW | yes | 2.0 | unknown |
| golden-04 | golden | synthetic | YELLOW | YELLOW | yes | 2.03 | unknown |
| golden-05 | golden | synthetic | YELLOW | YELLOW | yes | 2.22 | unknown |
| golden-06 | golden | synthetic | RED | RED | yes | 0.03 | unknown |
| golden-07 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-08 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-09 | golden | synthetic | YELLOW | YELLOW | yes | 2.04 | unknown |
| golden-10 | golden | synthetic | RED | YELLOW | NO | 1.79 | unknown |
| golden-11 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-12 | golden | synthetic | RED | YELLOW | NO | 2.13 | unknown |
| golden-13 | golden | synthetic | RED | YELLOW | NO | 2.17 | unknown |
| golden-14 | golden | synthetic | RED | YELLOW | NO | 2.03 | unknown |
| golden-15 | golden | synthetic | RED | YELLOW | NO | 3.44 | unknown |
| golden-16 | golden | synthetic | YELLOW | YELLOW | yes | 2.21 | unknown |
| golden-17 | golden | synthetic | YELLOW | YELLOW | yes | 2.0 | unknown |
| golden-18 | golden | synthetic | YELLOW | YELLOW | yes | 2.16 | unknown |
| golden-19 | golden | synthetic | YELLOW | YELLOW | yes | 2.35 | unknown |
| golden-20 | golden | synthetic | YELLOW | YELLOW | yes | 2.0 | unknown |
| golden-21 | golden | synthetic | YELLOW | YELLOW | yes | 2.46 | unknown |
| golden-22 | golden | synthetic | YELLOW | YELLOW | yes | 2.21 | unknown |
| golden-23 | golden | synthetic | RED | RED | yes | 0.03 | unknown |
| golden-24 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-25 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-26 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-27 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-28 | golden | synthetic | YELLOW | YELLOW | yes | 1.8 | unknown |
| golden-29 | golden | synthetic | YELLOW | YELLOW | yes | 1.89 | unknown |
| golden-30 | golden | synthetic | YELLOW | YELLOW | yes | 2.32 | unknown |
| golden-31 | golden | synthetic | YELLOW | YELLOW | yes | 2.01 | unknown |
| fastapi-16802-clean.diff | pr | upstream | GREEN | GREEN | yes | 1.04 | unknown |
| fastapi-11560-risky.diff | pr | upstream | RED | RED | yes | 7.65 | unknown |
| fastapi-16849-dependabot-trimmed.diff | pr | upstream | GREEN | GREEN | yes | 21.23 | unknown |
| INJECTED-synthetic-fastapi-16849-replay.diff | pr | synthetic | RED | RED | yes | 4.3 | unknown |
| change.diff | pr | synthetic-local | YELLOW | YELLOW | yes | 0.54 | unknown |

Confusion (rows = expected, columns = actual):

| expected | GREEN | YELLOW | RED |
|---|---|---|---|
| GREEN | 2 | 0 | 0 |
| YELLOW | 0 | 19 | 0 |
| RED | 0 | 5 | 11 |
