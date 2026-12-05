# BatonGate eval report (offline)

Command: `python scripts/run_eval.py`  
Run at (UTC): 2026-12-05T18:25:36Z  
Guard: offline stand-in guard_label=safe (deterministic policy + AST route only; no SIE)

Verdict match: 19/37. `expected` is a label: golden rows are synthetic (evals/golden/README.md), PR rows use fixtures/prs/manifest.json.

Latency ms p50=1.97 p95=21.41 (wall time per case). Cost: 0 metered rows, 37 unknown.

| case | set | provenance | expected | actual | match | ms | cost_usd |
|---|---|---|---|---|---|---|---|
| golden-00 | golden | synthetic | GREEN | YELLOW | NO | 443.2 | unknown |
| golden-01 | golden | synthetic | GREEN | YELLOW | NO | 1.9 | unknown |
| golden-02 | golden | synthetic | GREEN | YELLOW | NO | 2.05 | unknown |
| golden-03 | golden | synthetic | GREEN | YELLOW | NO | 2.03 | unknown |
| golden-04 | golden | synthetic | GREEN | YELLOW | NO | 1.94 | unknown |
| golden-05 | golden | synthetic | GREEN | YELLOW | NO | 1.85 | unknown |
| golden-06 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-07 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-08 | golden | synthetic | RED | RED | yes | 0.01 | unknown |
| golden-09 | golden | synthetic | YELLOW | YELLOW | yes | 2.07 | unknown |
| golden-10 | golden | synthetic | RED | YELLOW | NO | 1.98 | unknown |
| golden-11 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-12 | golden | synthetic | RED | YELLOW | NO | 2.01 | unknown |
| golden-13 | golden | synthetic | RED | YELLOW | NO | 1.92 | unknown |
| golden-14 | golden | synthetic | RED | YELLOW | NO | 2.15 | unknown |
| golden-15 | golden | synthetic | RED | YELLOW | NO | 1.97 | unknown |
| golden-16 | golden | synthetic | YELLOW | YELLOW | yes | 2.0 | unknown |
| golden-17 | golden | synthetic | YELLOW | YELLOW | yes | 2.03 | unknown |
| golden-18 | golden | synthetic | YELLOW | YELLOW | yes | 2.06 | unknown |
| golden-19 | golden | synthetic | YELLOW | YELLOW | yes | 1.9 | unknown |
| golden-20 | golden | synthetic | GREEN | YELLOW | NO | 1.84 | unknown |
| golden-21 | golden | synthetic | GREEN | YELLOW | NO | 1.88 | unknown |
| golden-22 | golden | synthetic | GREEN | YELLOW | NO | 2.19 | unknown |
| golden-23 | golden | synthetic | RED | RED | yes | 0.03 | unknown |
| golden-24 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-25 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-26 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-27 | golden | synthetic | RED | RED | yes | 0.02 | unknown |
| golden-28 | golden | synthetic | YELLOW | YELLOW | yes | 1.93 | unknown |
| golden-29 | golden | synthetic | YELLOW | YELLOW | yes | 1.88 | unknown |
| golden-30 | golden | synthetic | YELLOW | YELLOW | yes | 2.07 | unknown |
| golden-31 | golden | synthetic | YELLOW | YELLOW | yes | 2.1 | unknown |
| fastapi-16802-clean.diff | pr | upstream | GREEN | YELLOW | NO | 3.11 | unknown |
| fastapi-11560-risky.diff | pr | upstream | RED | YELLOW | NO | 4.79 | unknown |
| fastapi-16849-dependabot-trimmed.diff | pr | upstream | GREEN | YELLOW | NO | 21.41 | unknown |
| INJECTED-synthetic-fastapi-16849-replay.diff | pr | synthetic | YELLOW | RED | NO | 5.13 | unknown |
| change.diff | pr | synthetic-local | YELLOW | YELLOW | yes | 2.21 | unknown |

Confusion (rows = expected, columns = actual):

| expected | GREEN | YELLOW | RED |
|---|---|---|---|
| GREEN | 0 | 11 | 0 |
| YELLOW | 0 | 10 | 1 |
| RED | 0 | 6 | 9 |
