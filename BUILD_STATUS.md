# BatonGate build status

Updated by W2c (docs) after wave-1 lanes A–E. Source of each line: `.superpowers/sdd/lane-*-report.md`, `docs/sie-live-notes.md`.

## Done

- [x] SIE SDK pinned (`sie-sdk==0.11.6`, Python 3.12). Docker `api` service runs against SIE Serverless; optional `local-sie` profile (`docs/RUNBOOK.md`).
- [x] `/gate` code paths for rerank `score()`, PII `extract()`, guard `chat_completions()`; Qwen3Guard output parser fixed to the real `Safety: X\nCategories: Y` shape.
- [x] Live prewarm of 6 models on Serverless (38 s total): embed, rerank, pii_ner, guard_qwen, narrate, decide. Live rerank, PII extract and guard calls returned OK.
- [x] Leak scan module (`src/freezer/leak.py`) with one live bge-m3 check. A renamed near-duplicate scored 0.909 and passed under the 0.92 threshold.
- [x] Freezer manifest pins the registry image digest and SIE-catalog model revisions (re-run `make freeze` after the last commit).
- [x] Narrate (`Qwen/Qwen3.5-4B`) and decide (`fastino/GLiNER2.5-Decide`) modules with offline tests.
- [x] Sandboxed remediation agent, real PR fixtures with provenance (`docs/DEMO-DATA.md`), offline eval: 19 of 37 labels matched (`evals/prs/report.json`, 2026-12-05T18:25:36Z).
- [x] README, SIE model table, THIRD-PARTY-NOTICES and `docs/SUBMISSION.md` match the code as read on this branch.

## Still pending

- [ ] Wave-2 integration: wiring of leak scan, narrate and decide into `/gate` is in progress in uncommitted changes; confirm after merge.
- [ ] A successful live `/gate` guard receipt (latest recorded full run was RED, `guard:error`).
- [ ] Live results for narrate, decide, remediation and `run_eval.py --live` (none run).
- [ ] 20-row metering sample (14/20 at last check).
- [ ] Re-run `make freeze` after all commits, then `make verify`.
- [ ] Build `evidence/evidence.json` (absent).
- [ ] Record the demo video showing SIE working (human).
- [ ] Match the README opening to the problem-statement doc (not readable without sign-in; human).
- [ ] Submit by Dec 7; Kiro credits RSVP closes Dec 5 (human).
- [ ] Reconcile inherited `web/` with the single-HUD scope in `PLAN.md`.
