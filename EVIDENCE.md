# BatonGate evidence index

> This index is under the 80-line cap. It intentionally does not substitute
> planned, synthetic, or unavailable data for a measured run.

## Run receipt

| Field | Value |
|---|---|
| Full `/gate` run | Repeat POST on 2026-12-05: `RED`, `guard:error` / `guard_error`, 5545 ms, `evidence_id=ev_91c2c72ac3e6`; fail-closed, not a successful remote guard |
| Gate metering | Three sanitized call receipts: credits `1 + 2 + 1 = 4`; all `served_by=local`; `upstream` absent; `cost_usd=null`. Current source propagates rerank metering, but this full gate failed at the guard |
| SIE smoke | One encode succeeded on 2026-12-04: `BAAI/bge-m3`, 1024 dimensions |
| Reranker smoke | One corrected call succeeded: `served_by=local`, request `01a24211-9cdd-7b42-b212-70698ce5d178`, 1 credit; `cost_usd` absent |
| Live demo score | `Qwen/Qwen3-Reranker-0.6B`; top score `0.9994370937347412`; request `01a24241-683a-7aa1-912f-8cf21abc8695`; `served_by=local`; 1 credit; USD cost not returned |
| Video | Not recorded in this repository |
| Commit | Obtain with `git rev-parse HEAD` at presentation time |
| Evidence bundle | Create and validate with `make evidence` then `make verify` |

The final integrated full suite passed `252` tests with `1` skipped under
Python 3.11 after the chunk-boundary and startup-readiness fixes. Python 3.12
source compilation passes, but pytest and FastAPI are unavailable there. This
code-test evidence does not
replace a successful live guard, complete freezer digests, a run bundle, or
exact 20/20 metering. Historical pre-fix evidence recorded a 13-row ledger and
an earlier live failure; it is retained only as history, not current source
behavior. The latest receipt contains three sanitized calls and proves neither
remote service nor successful guard completion.

## Offline gate checks (latest update 2026-12-05)

| Check | Result |
|---|---|
| Freezer integrity / strict completeness | Strict completeness remains pending: image/model pins are `pending-prewarm`; manifest records SDK `0.11.5` |
| `docker compose config -q` | PASS |
| `scripts/verify_chain.py ledger/audit.jsonl` | PASS: `CHAIN VALID` |
| Run evidence / evidence directory | FAIL: `evidence/evidence.json` absent; no bundles found |
| `scripts/verify_metering.py ledger/audit.jsonl` | FAIL: 14/14 rows structurally valid, 20 required |
| `eval/eval_lane1.py --no-write` | PASS: 35 synthetic cases; precision 0.600, recall 1.000 |
| Offline pytest suite | PASS: 252 passed, 1 skipped under Python 3.11 (2026-12-05); Python 3.12 compileall passes, but pytest/FastAPI are absent there |
| Compliance assets and source scan | PASS: MIT license, notices, AI-use section present; no AGPL/trufflehog source in `src/` |
| `make verify` | Not runnable: GNU Make is not installed; recipe commands were run individually |
| Docker startup | Not run: Docker Desktop engine is unavailable |

The ignored local WORM file is append-only and was preserved. It now has 14
rows and verifies as `CHAIN VALID`. Earlier route-test rows and the historical
13-row/live result do not establish current live success. The latest gate
receipt is fail-closed and must not be presented as a successful remote guard.

## Claim boundary and receipt

| Claim | Checked-in receipt | Presentation rule |
|---|---|---|
| The gate accepts a `diff` and `budget_cents` request. | `src/api/main.py::GateRequest` | `demo/90sec.sh` sends only those supported fields. |
| Missing SIE guard input fails closed. | `src/api/main.py::build_verdict`; `tests/test_api.py` | A live demo must show the returned verdict, not pre-script GREEN. |
| The #11560 offline excerpt is synthetic. The fetched upstream PR diff statically shows the new helper returns the parsed bearer parameter without an empty-token check. | `fixtures/fastapi-11560/oauth2_head_excerpt.py`; [PR #11560 diff](https://github.com/fastapi/fastapi/pull/11560/files) | Say “guard missing from fetched code”; never claim a live 200 or use the synthetic excerpt as upstream code. |
| #15192/#15220 establish sibling-helper history. | `fixtures/fastapi-11560/README.md` | Keep sibling history distinct from the static #11560 diff finding. |
| Local SIE image ID and model weight digests remain pending prewarm; manifest records SDK `0.11.5`. | `freezer/manifest.json`; `src/freezer/freeze.py` | Do not present the manifest as a completed live model freeze. |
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

If the runner exits 2, switch to the labeled recording; do not claim it proves
equivalence with a successful live run.
