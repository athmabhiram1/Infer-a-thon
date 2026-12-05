# Rubric map: claims that can be checked

| Criterion | Checked-in proof | Honest demo boundary |
|---|---|---|
| Innovation | `ARCHITECTURE.md` M1-M4; `src/gate/router.py` | Describe the staged design; do not claim an unrecorded model result. |
| Technical execution | `src/api/main.py`; `Makefile`; `tests/test_api.py` | Show a live response or state that the service is unavailable. |
| Safety | `src/guard/policy.py`; `tests/test_pr11560.py` | Redact sensitive strings and distinguish synthetic fixtures from upstream code. |
| Meaningful SIE use | `rules.yaml`; `src/gate/sie_client.py`; `src/gate/freeze_leak.py`; README "SIE model use" table | `/gate` calls rerank `score()`, PII `extract()` and guard `chat_completions()`. Show the live call (`scripts/prewarm.py`, `scripts/sie_live_demo.py`) in the video; a successful full `/gate` guard receipt is still pending. |
| Evaluation | `evals/prs/report.json` and `report.md`; `scripts/run_eval.py`; `evals/golden/` | Offline run (2026-12-05T18:25:36Z): 19 of 37 labels matched, no SIE, cost unknown. Quote it as is. Golden cases are synthetic; only three PR diffs are upstream. No `--live` result is committed. |
| Evidence integrity | `src/ledger/worm.py`; `src/ledger/evidence.py`; `src/freezer/freeze.py`; `freezer/manifest.json` | Manifest holds image digest and SIE-catalog model revisions; it must be re-frozen after the last commit. `evidence/evidence.json` is not yet generated; missing ledger fields stay unknown. |
| UX | `ui/cockpit.html`; `demo/90sec.sh` | The runner prints API output rather than fabricated verdicts; a failure exits 2. |
| SRE lane | `src/sre/`; `fixtures/inventory/`, `fixtures/webhooks/`; `evals/sre/` | Synthetic inventories only. Present a dry-run with approval/evidence only if `BATONGATE_APPROVER_*` is set; otherwise mark the beat unavailable. |

## Presentation checklist

- Keep the URL bar visible and show the command plus its raw API/evidence output.
- Label every local replay payload **SYNTHETIC / INJECTED**.
- Do not state a readiness score, cost, route, hash match, or counterfactual
  unless the visible live record supplies it.
- Do not claim that FastAPI #11560 contains an injected trap or returns 200 for
  an empty Bearer token; see `fixtures/fastapi-11560/README.md`.
