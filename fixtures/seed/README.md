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
