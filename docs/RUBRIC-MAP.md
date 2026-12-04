# Rubric map: claims that can be checked

| Criterion | Checked-in proof | Honest demo boundary |
|---|---|---|
| Innovation | `ARCHITECTURE.md` M1-M4; `src/gate/router.py` | Describe the staged design; do not claim an unrecorded model result. |
| Technical execution | `src/api/main.py`; `Makefile`; `tests/test_api.py` | Show a live response or state that the service is unavailable. |
| Safety | `src/guard/policy.py`; `tests/test_pr11560.py` | Redact sensitive strings and distinguish synthetic fixtures from upstream code. |
| Meaningful SIE use | `rules.yaml`; `src/gate/sie_client.py` | Model IDs are configured; a live invocation requires its own evidence. |
| Evaluation | `evals/golden/lane1_golden.jsonl`; `evals/golden/README.md` | Corpus cases are synthetic replay inputs, not a benchmark result or upstream diff set. |
| Evidence integrity | `src/ledger/worm.py`; `src/ledger/evidence.py`; `freezer/manifest.json` | Pending-prewarm model pins and missing ledger fields must remain visibly incomplete/unknown. |
| UX | `ui/cockpit.html`; `demo/90sec.sh` | The runner prints API output rather than fabricated verdicts; a failure exits 2. |
| SRE lane | `src/sre/`; SRE tests/fixtures when present | Present only a live dry-run with approval/evidence, otherwise mark the beat unavailable. |

## Presentation checklist

- Keep the URL bar visible and show the command plus its raw API/evidence output.
- Label every local replay payload **SYNTHETIC / INJECTED**.
- Do not state a readiness score, cost, route, hash match, or counterfactual
  unless the visible live record supplies it.
- Do not claim that FastAPI #11560 contains an injected trap or returns 200 for
  an empty Bearer token; see `fixtures/fastapi-11560/README.md`.
