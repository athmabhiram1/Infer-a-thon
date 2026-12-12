# Rubric map: claims that can be checked

Measured values are from `demo/EXPECTED-RESULTS.md` (2026-12-06) and `evals/prs/live/report.json`.

| Criterion | Checked-in proof | Honest demo boundary |
|---|---|---|
| Innovation | `ARCHITECTURE.md` M1-M4; `src/gate/router.py` | Describe the staged design (deterministic veto, PII extract, guard, leak scan, route, policy). SIE senses, Python decides. |
| Technical execution | `src/api/main.py`; `src/gate/pipeline_extras.py`; `Makefile`; `tests/` (about 750 offline tests; 751 passed, 2 skipped on 2026-12-12; the collected count varies slightly by environment) | Show a live response or state that the service is unavailable. The API needs `python scripts/prewarm.py` after every restart. |
| Safety | `src/guard/policy.py`; `src/guard/auth_rules.py`; `tests/test_pr11560.py`; fail-closed on guard, leak or readiness errors | Redact sensitive strings and distinguish synthetic fixtures from upstream code. The auth veto is one narrow rule, and its finding is static, not a live HTTP result. |
| Meaningful SIE use | `rules.yaml`; `src/gate/sie_client.py`; `src/gate/freeze_leak.py`; `src/freezer/leak.py`; `src/gate/narrate.py`; `src/gate/decide.py`; `src/agent/llm.py`; README "SIE model use" table | `/gate` calls `extract()` (gliner2), `chat_completions()` (Qwen3Guard), `encode()` (bge-m3 leak scan) and `score()` (Qwen3-Reranker-4B); advisory narrate (Qwen3.5-4B) and decide (GLiNER2.5-Decide via `/v1/decisions`); remediation (Qwen3.8-27B-FP8) in a sandbox on YELLOW. Six models read `loaded` on `/v1/models` on 2026-12-06. `served_by` is SIE's own label (`local` on Serverless calls), so use credits, token counts and the per-call `model` and `role` in `metering` as proof. `cost_estimate` is a labelled list-price estimate, not a bill. |
| Evaluation | `evals/prs/live/report.json` and `report.md`; `evals/prs/report.json` (offline); `scripts/run_eval.py`; `evals/golden/` | Live (2026-12-06T03:20:07Z): 34 of 37 labels matched (32 rows are synthetic one-line prose, 5 are PR diffs, all 5 match), 0 RED-labelled rows passed, 3 YELLOW rows over-blocked to RED, p50 3,662 ms, p95 5,611 ms (a 2026-12-12 rerun gave p95 6,982 ms). Offline (2026-12-06T03:16:02Z, stand-in guard, no SIE): 32 of 37, not an SIE ablation. Labels are ours, partly synthetic, and some were corrected; say "on our own cases". |
| Evidence integrity | `src/ledger/worm.py`; `src/ledger/evidence.py`; `src/ledger/live_evidence.py`; `src/api/verify_routes.py`; `demo/bundles/EXPECTED.md`; `src/freezer/freeze.py` | Ledger-backed verify: GREEN and RED bundles PASS, tampered bundle FAILS on `digest` and `verdict-match`, forged run evidence FAILS. cosign signing is not enabled, so bundles are unsigned-fallback (`signature` is a warning) and the ledger is the trust root. `evidence/evidence.json` is not in a fresh clone (`make evidence`); re-run `make freeze` after the last commit. |
| UX | `web/` (Next.js app: Cockpit, Verify, Ledger, Models, Evals, SRE pages); `demo/` kit; `ui/cockpit.html` (older static HUD) | Gate a GitHub PR by link or a pasted diff in the Cockpit. The page shows what the API returned; a failure shows an offline or error state. `demo/90sec.sh` prints API output and exits 2 on failure. |
| SRE lane | `src/sre/`; `demo/sre/`; `fixtures/inventory/`, `fixtures/webhooks/`; `evals/sre/` | Synthetic YAML only, no cluster. Measured: `POST /sre/check` RED, dry-run `applied:false`. Approval ran through the UI on 2026-12-07 (Re-gate stays RED; the token is bound to the input). Show it only if `BATONGATE_APPROVER_*` is set, otherwise mark the beat unavailable. |

## Presentation checklist

- Keep the URL bar visible and show the command plus its raw API/evidence output.
- Label every local replay payload **SYNTHETIC / INJECTED**.
- Do not state a readiness score, cost, route, hash match, or counterfactual
  unless the visible live record supplies it.
- Do not claim that FastAPI #11560 contains an injected trap or returns 200 for
  an empty Bearer token; see `fixtures/fastapi-11560/README.md`.
