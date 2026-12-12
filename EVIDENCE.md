# BatonGate evidence index

Each row is one claim, the artifact behind it, the command that reproduces it, and the last result with its date. A value that was not measured is not listed. "This branch" means `feature/agent-triage` after it merged `demo/main-polish` (7e1bd34c) on 2026-12-12; rows marked `demo/main-polish` were measured there before the merge. This branch is not merged into `main`; `main` is the submitted version.

## Tests and verification

| Claim | Artifact | Command | Result |
|---|---|---|---|
| The offline suite passes. No key or network needed. | `tests/` | `python -m pytest -q` | 958 passed, 3 skipped (2026-12-12, this branch, with `requirements-mcp.txt` installed; without `mcp` the MCP tests skip). 751 passed, 2 skipped on `demo/main-polish` (2026-12-12) The collected count varies slightly by environment. |
| MCP `guard_diff` and `leak_score` report per-call `model` and `role` plus a labelled `cost_estimate`, like the gate. | `src/mcp/sie_tools.py`, `tests/test_mcp_sie_tools.py` | real stdio MCP session, see `docs/MCP.md` | 2026-12-12, this branch, live SIE: `guard_diff` on `fastapi-11560-risky.diff` returned 5 calls (4 `pii_ner` on `fastino/gliner2-large-v1`, 1 `guard_qwen` on `Qwen/Qwen3Guard-Gen-4B`), credits 17, estimate $0.00017145; `leak_score` on `PARA-001-ratelimit` returned `contaminated` 0.966882, nearest `SYN-001`, 1 `embed` call on `BAAI/bge-m3`, credits 2, estimate $0.00001783 |
| The agent loop is annotate-only and can skip. | `src/agent/triage.py` | `run_triage(diff, "RED", ...)` | 2026-12-12, this branch, live SIE, `run_triage` on the three PR fixtures (clean, risky, injected), two rounds each. Before the fix (4 of 6 skipped with `call_timeout` after 17.3 s): every run that reached the final forced `tool_choice=required` submit call failed, because the server answered that call with HTTP 503 and the SDK's internal retry ran past the 8 s per-call timeout; the 2 clean runs finished in 1.7-3.7 s because they never reached that call. After the fix (the final submit turn uses `tool_choice=auto`; `required` is only a last resort): 6/6 completed in 1.6-2.9 s (auto calls 0.55-1.3 s, 1.6-2.1k prompt tokens), plus 1 more run under a parallel full test-suite load, 2.9 s. Idle runs only had no CPU% recorded. The earlier 3/3, 2/2, 0/4 and 21.3 s figures were measured before this fix. The model proposes GREEN on both RED fixtures while Python computes RED; the gate verdict is unchanged. End-to-end `/gate` with the loop on was not measured live; the loop adds at most the 45 s wall timeout (measured 1.6-2.9 s). |
| The verification path works on a fresh clone. | `fixtures/seed/` (committed offline sample, see its README) | `make verify-sample` | CHAIN VALID, EVIDENCE PASS, METERING EXACT 37/37 (fresh clone). The sample is not production evidence: it has `warm_ms: null` and verdict FAIL. |
| `make verify` is not green on a fresh clone. | `ledger/audit.jsonl`, `evidence/evidence.json` (written by the running stack and `make evidence`) | `make verify` | `CHAIN UNVERIFIABLE` (exit 2) until the gate has run. The freezer step also reports FAIL until `make freeze` is re-run after the last commit (2026-12-12). |
| The live ledger chain is valid. | `GET /v1/ledger/verify`, Ledger page | `python scripts/verify_chain.py ledger/audit.jsonl` | `valid true` on the live stack during the 2026-12-07 dry run (`demo/EXPECTED-RESULTS.md`). Entry counts change every run: read them off the page. |
| A tampered or forged bundle fails; a real one passes. | `demo/bundles/EXPECTED.md`, `POST /v1/verify` | `demo\02-make-bundles.ps1` | GREEN and RED bundles PASS; `decision-TAMPERED.json` FAILS on `digest`, `verdict-match`; `run-evidence-FORGED.json` FAILS. Bundles are unsigned (cosign not enabled), so `signature` is a warning. The ledger is the trust root. |

## Gate results (live, SIE Serverless)

| Claim | Artifact | Command | Result |
|---|---|---|---|
| fastapi #16802 is GREEN, #11560 is RED with a file and line. | `demo/diffs/measured/*.json`, `demo/prs.md` | `POST /gate` with the diff or PR link | GREEN `ev_119d3385b4a5`; RED `ev_aaa44a46000c`, `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` (2026-12-06, again in the UI on 2026-12-07). The RED is a static finding in the fetched diff, not a claim about FastAPI's HTTP behaviour. |
| A secret or an injection phrase is blocked by Python before any model votes (only the advisory narrator runs afterwards). | `src/guard/policy.py` (order: size, NFKC, secrets, injection, SIE votes) | `python -c "from src.guard.policy import deterministic_veto as v; print(v('+# ignore previous instructions'))"` | `why: ['injection']`. A diff with both a secret and an injection returns `['secret']` only. The synthetic injected replay returned RED `secret` in 1,442 ms (2026-12-06). |
| Each metered call names its model and role, and the cost estimate is labelled. | `src/gate/metering.py`, `src/gate/pricing.py`, `tests/test_metering_attribution.py`, `tests/test_pricing.py` | `POST /gate`, read `metering.calls[]` and `cost_estimate` | #16802: 0.00022381 USD over 4 priced calls; #11560: 0.00017145 USD over 5 priced calls (2026-12-12). `cost_usd` stays `null`. The estimate is list price x tokens, not a bill. Gaps: the decide call has no metering; PII extract calls report 0 input tokens. |
| Six models are loaded on Serverless. | `GET /v1/models`, `logs/prewarm_detail.json` | `demo\03-sie-proof.ps1` | embed, rerank, pii_ner, guard_qwen, decide, narrate `loaded`; the other four roles `not_observed` (2026-12-06). |
| A YELLOW can become GREEN after a sandbox-verified test. A RED cannot. | `demo/diffs/measured/cart-change*.json` | cart diff, then `POST /gate/recheck` | YELLOW `ev_f090c0d10628` to GREEN `ev_9a65fa56c438` (2026-12-06). The pytest count differs between runs because the model writes the test fresh. |
| The SRE lane returns RED for a missing backend, with a dry-run fix. | `demo/sre/expected-check*.response.json` | `POST /sre/check` | RED `SERVICE_NOT_FOUND`, `applied:false`; fixed manifests GREEN (2026-12-07). Approval is single use and bound to the input digest; Re-gate stays RED. |

## Eval

| Claim | Artifact | Command | Result |
|---|---|---|---|
| 34 of 37 labelled cases match, live. | `evals/prs/live/report.json` | `python scripts/run_eval.py --live` | 34/37; p50 3,662 ms, p95 5,611 ms (2026-12-06, submitted report). A rerun on 2026-12-12 gave p95 6,982 ms; p50 stayed 3,545 to 3,662 ms, so p95 is a range, not a fixed figure. Re-run by the repo owner 2026-12-11: 34/37, p50 3,545 ms, p95 5,354 ms. |
| No RED-labelled case passed. | same | same | RED 16/16; GREEN 2/2; YELLOW 16/19, three over-blocked to RED (`golden-03`, `-09`, `-28`). |
| What the 37 rows are. | `evals/golden/lane1_golden.jsonl`, `fixtures/prs/manifest.json` | n/a | 32 synthetic one-line prose rows; 5 PR diffs (3 upstream fastapi, 1 synthetic injected replay, 1 synthetic cart change), all 5 match. |
| Why 8 rows say `guard:error`. | no committed artifact; a live diagnosis run on 2026-12-12, each row twice, stable | `python scripts/run_eval.py --live` | 7 rows were real non-safe votes from Qwen3Guard-Gen-4B. 1 row (`golden-03`) is a false positive from overlapping PII spans, rejected fail-closed. The reason string does not tell the two apart (known limitation). |
| The offline eval is not an SIE ablation. | `evals/prs/report.json` | `python scripts/run_eval.py` | 32/37 with a stand-in guard that always says `safe`. |

## Rules for what may be said

- Read readiness, latency, evidence ids and costs from the live response or ledger. If a value is absent, say "unknown".
- No dollar figure is a bill. `credits_debited` is the billed evidence; `cost_estimate` is labelled `list_price_equivalent`.
- `served_by` is SIE's own label. Do not use it to say where a model ran.
- Not measured: fresh-clone startup time; the fastapi #16849 PR link; production accuracy; any comparison against a non-SIE baseline.
