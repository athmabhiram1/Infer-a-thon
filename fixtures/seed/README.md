# Sample seed (not production evidence)

`audit.sample.jsonl` and `evidence.sample.json` let a fresh clone run the verification scripts
before any gate traffic exists: `make verify-sample`.

They were generated offline by `python scripts/build_seed.py` (also `make seed`). The script runs
the golden corpus and PR fixtures through the real `build_verdict` (offline guard stand-in, no SIE),
writes each row with the real WORM writer, appends one SRE check, and builds the evidence with the
same collector as `make evidence`.

This is a sample, not a live run. Most verdicts are YELLOW because the offline router has no SIE,
and `evidence.sample.json` has `warm_ms: null` and verdict `FAIL` since no prewarm receipt exists
offline. The real `make verify` still checks `ledger/audit.jsonl` and `evidence/evidence.json`.

On `feature/agent-triage` the sample was regenerated after merging `demo/main-polish` (2026-12-12),
with `SIE_API_KEY`/`SIE_BASE_URL` unset. The agent triage loop is not involved: `build_seed.py`
runs the cases through `scripts/run_eval.py`, whose `build_verdict` call passes no `agent_fn`
(only the `/gate` route passes one), so
`BATONGATE_AGENT_LOOP` has no effect on the seed and generation stays hermetic and offline.
