Historical status document (2026-12-12): the numbers below are from 2026-12-06 and are kept as written. See README.md for current figures.

# BatonGate build status

Updated by the truth pass on branch `lane/frontend` (backend + web integrated). Measured values come from `demo/EXPECTED-RESULTS.md` (2026-12-06) and `evals/prs/live/report.json`; lane reports are in `.superpowers/sdd/`.

## Done

- [x] SIE SDK pinned (`sie-sdk==0.11.6`, Python 3.12). Docker `api` service runs against SIE Serverless; optional `local-sie` profile (`docs/RUNBOOK.md`).
- [x] `/gate` calls `extract()` (gliner2), `chat_completions()` (Qwen3Guard, parser fixed for the real `Safety: X\nCategories: Y` shape), `encode()` (bge-m3 leak scan) and `score()` (Qwen3-Reranker-4B). Measured live 2026-12-06: GREEN, YELLOW and RED verdicts returned (the earlier `guard:error` fail-closed run of 2026-12-04 is superseded).
- [x] Narrate (`Qwen/Qwen3.5-4B`) and decide (`fastino/GLiNER2.5-Decide` via `/v1/decisions`) wired into `/gate` and `/gate/recheck` as advisory lanes (20 s deadline); both measured live 2026-12-06.
- [x] Leak scan wired into `/gate` after the veto and guard vote; contamination or error is RED; `leak_scan` stage passed on live runs.
- [x] Live prewarm 2026-12-06: 6 models, `/healthz` `loaded true`, `warm_ms 2047`. Six distinct models `loaded` on `/v1/models`.
- [x] Sandboxed remediation (`Qwen/Qwen3.8-27B-FP8`) on YELLOW, plus `POST /gate/recheck`: cart fixture YELLOW (`ev_f090c0d10628`) became GREEN (`ev_9a65fa56c438`), 6 tests passed, 2026-12-06. A RED cannot upgrade.
- [x] PR by link (`POST /v1/github/pr`, `POST /gate {pr_url}`) with server-fetched provenance: fastapi#16802 GREEN, #11560 RED, 2026-12-06, no `GITHUB_TOKEN`. #16849 link not exercised.
- [x] Ledger-backed Verify: bundle export, `GET /v1/evidence/run`, `POST /v1/verify`. GREEN and RED bundles PASS, tampered and forged FAIL (`demo/bundles/EXPECTED.md`). cosign signing is not enabled (unsigned fallback, ledger is the trust root).
- [x] Web app under `web/` (Next.js 16): overview, cockpit, decision, ledger, verify, models, evals, sre, how-it-works, run-locally. Run notes in README and `web/README.md`.
- [x] Demo kit under `demo/` (preflight, start, bundles, SIE proof scripts, script, checklist, real diffs, measured results).
- [x] Evals: live 34 of 37 (`evals/prs/live/report.json`, 2026-12-06T03:20:07Z, p50 3,662.35 ms, p95 5,611.13 ms); offline 32 of 37 (`evals/prs/report.json`, 2026-12-06T03:16:02Z). Labels are ours and partly synthetic.
- [x] Freezer manifest pins the registry image digest and SIE-catalog model revisions (re-run `make freeze` after the last commit).
- [x] `GET /v1/models/{id}/status` now reads the prewarm receipt like `GET /v1/models` (unit-tested). A running container needs a rebuild to pick it up.
- [x] README, SIE model table, THIRD-PARTY-NOTICES, `docs/SUBMISSION.md`, `docs/DEMO-SCRIPT.md` and `docs/RUBRIC-MAP.md` match the code and measured results listed above.
- [x] Offline test suite: 646 passed, 2 skipped (2026-12-06, `python -m pytest tests -q`).

## Still pending

- [ ] SRE approval flow exercised live (HTTP 503 on 2026-12-06: approvers not configured), and the approve plus re-gate path end to end.
- [ ] `demo/01-start.ps1` and `demo/90sec.sh` run end to end (syntax-checked only); fastapi#16849 PR link.
- [ ] Rebuild the API image to include the model-status fix, then prewarm again.
- [ ] `make evidence`, re-run `make freeze` after all commits, then `make verify` (needs `ledger/audit.jsonl` and `evidence/evidence.json`, absent in a fresh clone).
- [ ] cosign signing (optional; not enabled).
- [ ] Cost in USD: not metered (SIE reports credits).
- [ ] Record the demo video showing SIE working (human).
- [ ] Match the README opening to the problem-statement doc (not readable without sign-in; human).
- [ ] Submit by Dec 7; Kiro credits RSVP closed Dec 5 (human).
