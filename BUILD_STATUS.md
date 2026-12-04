# BatonGate build status

## Implemented and checked

- [x] SIE SDK paths are present: `/gate` uses rerank `score()`, PII `extract()`, and guard `chat_completions()`; isolated `encode()` and `score()` smokes succeeded.
- [x] README maps configured SIE models to their roles and source paths.
- [x] Latest full `/gate` attempt is recorded honestly as `RED` / `guard:error`; sanitized call metadata reported `served_by=local`, with no upstream or USD cost evidence.
- [x] Local WORM ledger has 14 structurally valid rows and a valid hash chain.
- [x] Feature branch is synced with `origin/main` at `6bdac6d4`.
- [x] Post-fix full suite under Python 3.11: 252 passed, 1 skipped, including the multi-token chunk-boundary PII and startup-readiness regressions.
- [x] Python 3.12 source compilation passes; this interpreter currently lacks pytest and FastAPI, so the full suite was not run there.
- [x] API readiness uses an atomic receipt bound to the current API startup; `/gate` returns RED/503 before inference until it validates. `loaded:true` proves model-specific `wait_for_capacity` warmups only for `embed` (`BAAI/bge-m3`) and `rerank_cheap_alt` (`Qwen/Qwen3-Reranker-0.6B`).

## Still pending

- [ ] Obtain a successful live `/gate` guard receipt and record its evidence.
- [ ] Reach the required 20-row metering sample (currently 14/20).
- [ ] Complete strict freezer verification; image and model revision digests remain pending (manifest records SDK `0.11.5`).
- [ ] Build and validate an evidence bundle; `evidence/evidence.json` is absent.
- [ ] Record a demo video that visibly shows SIE working; no video is recorded in the repository.
- [ ] Read the organizer Problem Statements document; its Google Docs URL/export was inaccessible in this session.
- [ ] Complete rehearsal and administrative submission steps.
- [x] Complete whole-branch review, scoped readiness re-review, and final offline verification.
- [ ] Reconcile the inherited UI scope: `PLAN.md` limits this slice to one static HUD, while `web/` already exists on `origin/main`. This branch does not modify `web/`.

The receipt does not prove that the active guard (`Qwen/Qwen3Guard-Gen-4B`), PII extractor (`fastino/gliner2-large-v1`), or 4B reranker loaded. Those roles remain unavailable under the current local CPU profile; therefore a valid prewarm receipt does not by itself make `/gate` ready for a successful verdict.
