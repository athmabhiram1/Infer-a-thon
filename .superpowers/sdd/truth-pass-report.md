# Truth-pass report (branch lane/frontend)

## Backend fix
- `GET /v1/models/{id}/status` (`src/api/main.py`) now checks the prewarm receipt first (same source as `GET /v1/models`), then per-process probes, and returns `unknown` only when neither lists the model.
- Tests: 4 new in `tests/test_read_routes.py` (receipt loaded, receipt omits model, no evidence, probe fallback). `tests/test_api.py::test_model_status_is_not_loaded_without_probe_evidence` now clears the receipt (the autouse fixture publishes one).
- Docker not rebuilt or restarted. The running container predates the fix; rebuild + prewarm to pick it up.

## Suite fixes needed to reach green (pre-existing failures, not caused by the status change)
- `demo/90sec.sh`: injected-payload title now contains the exact phrase `SYNTHETIC / INJECTED replay payload` required by `tests/test_demo_assets.py`.
- `fixtures/prs/.gitattributes` and `fixtures/cart/.gitattributes` (`-text`): `core.autocrlf=true` had checked fixtures out as CRLF, breaking the sha256 manifest test. Files were re-checked out as LF.

## Test result
`..\backend-live\.venv\Scripts\python.exe -m pytest tests -q`: 646 passed, 2 skipped.

## Claims corrected
- Stale: narrate, decide and bge-m3 leak scan "not wired into /gate" (README, SUBMISSION, DEMO-SCRIPT, BUILD_STATUS, RUBRIC-MAP). Now: wired; narrate/decide advisory; leak scan RED on contamination/error; measured live 2026-12-06.
- Stale: `/gate` "failed closed at guard:error" (README, SUBMISSION, BUILD_STATUS, RUBRIC-MAP). Now: live GREEN/YELLOW/RED verdicts per demo/EXPECTED-RESULTS.md; 2026-12-04 failure marked superseded.
- Stale: "no live eval", "19 of 37" (RUBRIC-MAP, BUILD_STATUS). Now live 34/37 (2026-12-06T03:20:07Z, p50 3,662.35, p95 5,611.13) and offline 32/37 (2026-12-06T03:16:02Z).
- Stale: remediation "timed out, no live result" (README). Now verified on cart fixture 2026-12-06 (6 passed, recheck GREEN).
- Stale: `web/` "inherited, not modified"; added web app pages/run/ports, `BATONGATE_API_URL` (default 8001 in next.config.ts), PR-by-link, ledger-backed Verify, demo kit.
- README reordered: title/tagline/problem-statement opening, SIE usage table with live-verified dates, quickstart, verification. Added optional `GITHUB_TOKEN`, port notes (API 8000 via `BATONGATE_API_PORT`, web 3000 via `npm run start`, another app may hold 3000), prewarm required after each restart.
- README mojibake (double-encoded UTF-8) fixed by rewriting as clean UTF-8.
- Commands: `make verify` documented as red in a fresh clone (needs `ledger/audit.jsonl`, `evidence/evidence.json`; `make evidence`). SUBMISSION commands now use `docker compose up -d --build api`, demo/ scripts, web steps. Every repo path referenced in the six docs was checked to exist.
- "What is real vs simulated": added PR-by-link, Verify/ledger, web app, status route rows; cosign not enabled (unsigned fallback, ledger trust root); `served_by` = `local` on Serverless (credits are better proof); SRE approval not exercised live (HTTP 503); remediation model not echoed in response.
- THIRD-PARTY-NOTICES: added web dependencies (licenses not re-verified against npm), stated that the Dockerfile installs no cosign/gitleaks/trufflehog, added granite and live-call note (granite confirmed present in `evals/sie_models_live.json`).

## Could not verify
- Live system was not queried; all measured values are copied from `demo/EXPECTED-RESULTS.md` and `evals/prs/live/report.json`.
- npm package licenses (web deps) not checked against the registry.
- Remediation model attribution (Qwen3.8-27B-FP8) is from the code path, since the response omits the model id.
- `make verify`, `demo/01-start.ps1`, `demo/90sec.sh` not run.
- The unused-in-code pip packages in requirements.txt (e.g. lancedb, scikit-learn, detect-secrets, GitPython) were not audited for actual use.
