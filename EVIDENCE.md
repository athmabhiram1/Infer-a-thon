# BatonGate evidence index

> This index is under the 80-line cap. It intentionally does not substitute
> planned, synthetic, or unavailable data for a measured run.

## Run receipt

| Field | Value |
|---|---|
| Full `/gate` run | Not recorded in this repository |
| SIE smoke | One encode succeeded on 2026-12-04: `BAAI/bge-m3`, 1024 dimensions |
| Reranker smoke | One corrected call succeeded: `served_by=local`, request `01a24211-9cdd-7b42-b212-70698ce5d178`, 1 credit; `cost_usd` absent |
| Video | Not recorded in this repository |
| Commit | Obtain with `git rev-parse HEAD` at presentation time |
| Evidence bundle | Create and validate with `make evidence` then `make verify` |

The integrated offline suite passed `188` tests with `1` skipped on 2026-12-04.
This is code-test evidence only; it does not replace a full live `/gate` run,
complete freezer digests, a measured run receipt, or exact 20/20 metering.
The encode smoke reports no request trace, `served_by`, or cost and did not run
the full `/gate` path. The first reranker attempt failed in the local parser;
the corrected call succeeded and returned the metadata listed above. Its SDK
response exposed credits, not a USD cost, so the cost remains unknown.

## Offline gate checks (2026-12-04)

| Check | Result |
|---|---|
| Freezer integrity / strict completeness | Integrity PASS; strict FAIL because the SIE image digest and model revision SHAs are still pending (SDK `0.11.5` is present) |
| `docker compose config -q` | PASS |
| `scripts/verify_chain.py ledger/audit.jsonl` | PASS: chain valid |
| Run evidence / evidence directory | FAIL: `evidence/evidence.json` absent; no bundles found |
| `scripts/verify_metering.py ledger/audit.jsonl` | FAIL: 12/12 rows structurally complete, 20 required; row provenance is not a verified live-run sample |
| `eval/eval_lane1.py --no-write` | PASS: 35 synthetic cases; precision 0.600, recall 1.000 |
| Offline pytest suite | PASS: 188 passed, 1 skipped |
| Compliance assets and source scan | PASS: MIT license, notices, AI-use section present; no AGPL/trufflehog source in `src/` |
| `make verify` | Not runnable: GNU Make is not installed; recipe commands were run individually |
| Docker startup | Not run: Docker Desktop engine is unavailable |

The ignored local WORM file is append-only and was preserved. Earlier route-test
runs added rows before test isolation was fixed; its current contents are not a
verified live-run receipt and must not be used as one.

## Claim boundary and receipt

| Claim | Checked-in receipt | Presentation rule |
|---|---|---|
| The gate accepts a `diff` and `budget_cents` request. | `src/api/main.py::GateRequest` | `demo/90sec.sh` sends only those supported fields. |
| Missing SIE guard input fails closed. | `src/api/main.py::build_verdict`; `tests/test_api.py` | A live demo must show the returned verdict, not pre-script GREEN. |
| The #11560 offline excerpt is synthetic. The fetched upstream PR diff statically shows the new helper returns the parsed bearer parameter without an empty-token check. | `fixtures/fastapi-11560/oauth2_head_excerpt.py`; [PR #11560 diff](https://github.com/fastapi/fastapi/pull/11560/files) | Say “guard missing from fetched code”; never claim a live 200 or use the synthetic excerpt as upstream code. |
| #15192/#15220 establish sibling-helper history. | `fixtures/fastapi-11560/README.md` | Keep sibling history distinct from the static #11560 diff finding. |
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
