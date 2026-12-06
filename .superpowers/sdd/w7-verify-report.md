# w7 verify report (lane/backend-live)

Implemented ledger-authenticated verification: `src/api/verify_routes.py` (bundle, live run evidence, POST /v1/verify, 30/min per-IP limiter), `src/ledger/live_evidence.py` (shared collector, used by the API and `scripts/build_evidence.py`/`make evidence`), index entries in `main.py`, `docs/API-CONTRACT.md`, `tests/test_verify_routes.py`.

Tests: full suite 642 passed, 2 skipped (before the .env-loader tweak; test_evidence_run_sources + test_verify_routes re-run: 36 passed).

## Live results (docker api on :8001, real ledger, 63 entries)
| Case | Result |
|---|---|
| Bundle for latest decision (seq 62, RED) -> POST /v1/verify | pass=true; 9 checks pass, `signature`=warn (unsigned, cosign absent) |
| Same bundle with verdict flipped | pass=false; failed: digest, verdict-match |
| Forged run evidence (exact payload) | pass=false; failed: structure, worm-path, worm-entries, worm-head, evidence-populated |
| GET /v1/evidence/run -> POST /v1/verify | pass=true. verdict PASS: 6 models, 1 guard, warm_ms 2047, 63 entries, chain valid, demo GREEN/RED/SRE/YELLOW (a real SRE entry exists), metering present, base_url https://api.superlinked.com |

`evidence/evidence.json` rebuilt via `build_evidence.py --run-id live --from-sources` (PASS, 6 models, metering present, no hollow arrays; file is untracked/ignored).

## Notes
- Oversize body returns 413 (invalid JSON / non-object returns 400).
- Bundles from the old `write_bundle` flow lack the `ledger` object and fail `ledger-link` by design.
- Signed (cosign) bundles show `signature`=pass with a note that cosign identity is not verified server-side.
- A run-evidence file declaring verdict FAIL fails verification (`run-verdict`), even if it is honest.
- `make evidence` now uses `--from-sources` (RUN_ID defaults to `live`).
- Docker compose recreate briefly reported a name conflict but the new container came up healthy.
