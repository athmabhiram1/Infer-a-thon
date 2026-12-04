# BatonGate evidence index

> This index is under the 80-line cap. It intentionally does not substitute
> planned, synthetic, or unavailable data for a measured run.

## Run receipt

| Field | Value |
|---|---|
| Live run | Not recorded in this repository |
| Video | Not recorded in this repository |
| Commit | Obtain with `git rev-parse HEAD` at presentation time |
| Evidence bundle | Create and validate with `make evidence` then `make verify` |

## Claim boundary and receipt

| Claim | Checked-in receipt | Presentation rule |
|---|---|---|
| The gate accepts a `diff` and `budget_cents` request. | `src/api/main.py::GateRequest` | `demo/90sec.sh` sends only those supported fields. |
| Missing SIE guard input fails closed. | `src/api/main.py::build_verdict`; `tests/test_api.py` | A live demo must show the returned verdict, not pre-script GREEN. |
| The #11560 offline excerpt is synthetic. | `fixtures/fastapi-11560/oauth2_head_excerpt.py`; `tests/test_pr11560.py` | Never describe it as upstream code. |
| #15192/#15220 establish sibling-helper history. | `fixtures/fastapi-11560/README.md` | Do not infer #11560 behavior or a live empty-Bearer response. |
| Local SIE image ID and model weight digests remain pending prewarm. | `freezer/manifest.json`; `src/freezer/freeze.py` | Do not present the manifest as a completed live model freeze. |
| The golden corpus is synthetic test data. | `evals/golden/README.md` | It measures replay behavior only, not an upstream PR benchmark. |

## Measured values policy

Read readiness, model state, route, cost, latency, and hashes from the displayed
API response, ledger, or evidence bundle. If a value is absent, say "unknown".
No fixed readiness score, dollar amount, or counterfactual is approved for the
demo materials.

## Reproduction

```bash
make up
REPLAY_URL='file:///path/to/labeled-recording' demo/90sec.sh
make verify
```

If the runner exits 2, the live API did not provide a valid response. Switch to
the labeled recording; do not claim equivalence with the unavailable run.
