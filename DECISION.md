# DECISION (final, supersedes conflicts) — BatonGate v2
# Amendment 2026-12-03 (target repo): PRIMARY `fastapi/fastapi` pinned SHA (large production codebase — run `cloc` at build, never cite a count before measuring; MIT,
# active, 16.8k PRs; auth surface gives the RED veto story teeth; tests map 1:1).
# Runner-up `encode/httpx` if FastAPI CI proves slow. Rejected: flask/click (too small),
# textual (500MB clone), pydantic (Rust core), django (custom runner + DB matrix).
# Oracle's pytest pick dropped: the remediate loop runs the pytest *tool* (works on any repo),
# while FastAPI's OAuth2/token surface + PR volume win the demo. Showcase PRs: #16802 clean,
# #11560 risky, #16849 ambiguous. See PLAN.md §2.
# Amendment 2026-12-03 (external audit): SIE API mismatches fixed against
# superlinked.com/docs (score Item shapes, guard via chat_completions user-only,
# /v1/decisions for typed choices, no such /v1/models/{id}/status on SIE —
# ours is a wrapper route), Serverless-safe model pins, Dec 7 treated as hard
# cutoff, starvation-scheduler/trufflehog/LanceDB-mandatory/Ed25519 cut,
# eval downscoped 300→30–50, bounded YELLOW remediation agent added (Track 2 fit).

## WIN VERDICT (falsification run 2026-12-03 — confirmation vs devil's advocate)
# Amendment 2026-12-03 (ONCALL integration): BOTH lanes are main features sharing one engine —
# PR gate (primary) + SRE absent-cause lane (co-main, synthetic inputs only, no live cluster).
# Free-tier verdict (verified): TrueForge MIT self-hostable, no key needed; Daytona $200 one-time
# free credits (≈$0.16 for entire demo usage), local tempfile sandbox is DEFAULT with Daytona
# behind the same provider interface. Kill conditions: no live SIE call by D3; judge-chosen input
# breaks deterministic path in rehearsal; cold 503 on warmed path. Drop order if behind:
# HUD polish → calibration PNG → M2 recall → SRE fixture count (never below 1 working trap).

**Question:** does v2 actually win/place top-5 Track 2? **Answer: contender, not favorite — IF the 4 fixes below land. Otherwise wrapper.**

- Drivers survive (Moderate 70-85%): meaningful SIE beyond single embed is a *stated requirement* (High ≥85%: Luma + Internshala briefs agree); multi-primitive + ledger + proof differentiates (Darwin precedent, gate-winners elsewhere).
- Action bias wounds (Provisional): pure dashboards lose to do-something demos; enforcement gates that *enable* merge win (PRism, Gatekeeper, Sandtrap). Frame as merge-enabler, open with GREEN.
- Stubs kill (Strong): always-freeze/always-YELLOW + unwired SIE = slop under judge-chosen input. One real SIE call with trace/log is non-negotiable.
- Cold-start kills (Strong): 7-min colds, 503s, venue-WiFi SPOF. Pre-warm + hotspot + 60-sec backup recording mandatory.
- Crowding wounds (Provisional): same-track analogue AutoFix CI exists (CI fail → patch → green PR). Forgettable unless one-liner moment (rerank OFF→ON flip with margin + counterfactual $).
- Drop conditions: no live SIE call by D3 → cut to AST-only + disclose; judge-chosen input breaks deterministic path in rehearsal → freeze scope further; cold 503 on warmed path → colocated-only demo.

Verdict from adversarial review: **v1 scaffold is wrapper-risk (oracle + wrapper-test agree).**
`POST /gate` returns hardcoded YELLOW, router always abstains, zero SIE calls in `src/`.
Salvageable in 7 days **iff** depth moves into deterministic Python with SIE as sensors, never decider.
If LLM text ever flips GREEN→RED, Track 2 is lost.

## Final architecture (depth in Python, SIE senses)

```
diff ──▶ M1 BatonGate (AST decides) ──▶ M2 Freeze/Leak (hash decides)
              │ SIE rerank+extract = hints only
              ▼
         M3 Ledger+Guard (veto decides) ──▶ M4 Ready/Pack (score decides)
              │ SIE guard/classify = votes, regex/AST = veto
              ▼
         GREEN/YELLOW/RED + tests + owner + evidence_id
```

Seams: SIE (`SIEClient` only, local vs Serverless adapter) · Policy (`rules.yaml`+`policies/guard.yaml`, code never hardcodes) · Storage (SQLite + LanceDB/file, tmp copies in tests).

## KEEP — 4 depth features (each survives its deletion test)

1. **Call-graph blast-radius + test selector** — AST changed-funcs + callers + `pytest --collect-only` mapping → `{tests[], owner, margin}`. Without it, rename-12-lines vs auth-bypass-1-line are indistinguishable. Build first (D2).
2. **Fail-closed multi-signal veto** — regex + AST + calibrated SIE votes; `guard malformed → BLOCK`; NFKC homoglyph; `>128KiB` deny; budget veto. Without it, errors become silent ALLOWs.
3. **Frozen eval + contamination gate** — `sha256(prompt+tests+models+seed+git)` manifest; cosine>0.92 + verbatim-test grep → BLOCK. Without it, results are vibes.
4. **Metered ledger + signed pack** — `served_by` + hash chain + budget; `evidence.json` + 15-line MD matching HUD. Without it, $ claims are unverifiable.

## CUT — slop list (killed by oracle, do not build)

1. LLM narration as feature (1 template string max, never touches verdict)
2. Toy fair-scheduler + starvation flood demo → replaced by `queue_wait p50/p95` metric + `Retry-After` respect
3. Cockpit aesthetics beyond 1 table (`id|verdict|$|guard`) + `_debug/recent` ring buffer
4. Generic rerank top-100→3 with no corpus → gated: needs `data/exemplars.jsonl` n≥300 by D3 or rerank stays advisory-log only
5. PII-redact-then-forward-to-LLM path → secrets/PII BLOCK + `[REDACTED]`, never forward
6. Threshold curve PNGs as deliverables (keep `calibrate.py`, drop PNG worship)

## 3 features rivals CAN'T copy in a week (moat)

1. **Cost-vs-random ledger + sampling proof** — every decision emits `decision_id, pr_sha, score, tier, policy_hash, schema_version, tokens, $, model, sample_cohort?`; nightly replay prints `capture@10% vs random@10% vs human-only $, AUC, $/caught-bug` + mandatory 10% green→human sample. Sonar/Endor/Arcjet log decisions but never prove economic win over random.
2. **WORM pack + schema-identity** — frozen `policy.yml` hash-pinned from base branch, unknown→human, `evidence/DECISION_ID.json` (`$schema: batonGate/v1` + `policy_hash`), Sigstore/git-notes append-only. AI CodeOps has packs but cloud-locked; AGT audit is generic.
3. **Cold-start deterministic brief + simulator** — zero-history `git diff merge-base..head` + import-graph brief (`Review first / Safe to skim`, fixed check questions, top-5 arch facts) + `simulate` green/yellow/red counts before merging policy. Sonar needs history/coverage; LLM gates need keys and are non-deterministic.

## SIE depth adds — ONLY if falsification passes (ranked)

1. **Rerank ladder** (3-4h): bge-reranker-v2-m3 vs Qwen3-0.6B vs MiniLM; keep iff measurable nDCG win on own-traffic, else cut.
2. **Hybrid dense+sparse** (5h): `bge-m3 output_types=[dense,sparse]` + RRF; keep iff dense-only recall@10 <0.90 on own-traffic with n≥200 exemplars.
3. **LoRA gliclass/decide** (8-12h): keep iff ≥300 labeled diffs AND zero-shot precision@80%-recall misses SLO. Never week-1.
4. **Docling/SigLIP** (6h): keep iff eval traffic has image diffs (screenshots/Grafana). Else cut (CUDA-only, 4-min cold).
5. **Text2SQL ledger / 27B agent ladder**: CUT. Violates deterministic invariant (ledger) and cost invariant (27B dwarfs narration).

## Demo 90s (5 proof zones, designer spec in chat 2026-12)

0-15s readiness badge (`LOADED 92/100`, no 503) → 15-30s GREEN rename → 30-45s RED auth-bypass (fastapi#11560: missing empty-Bearer guard, pattern from #15192/#15220 — never claim a live 200) with rerank OFF→ON flip (margin + counterfactual $ read live from the ledger; 0.04→0.31 / $0.018→$0.0004 were illustrative targets, replace with measured values at rehearsal) → 45-60s calibration PNG + lock hash → 60-75s WORM verify live → 75-90s quote-locked evidence, `make verify` same hashes. Trap answers pre-loaded: "LLM only narrates" / "fail-closed with badge" / "cost from headers+ledger, replay it" / "guard missing from fetched code, harness proves it".

## 7-day order (23.5h, drop conditions in cut-list lane)

D1 boot+skeleton (4h) · D2 router AST core (3h) · D3 ledger+guard (3.5h) · D4 calibration (2h) + queue metric (1h, scheduler cut) · D5 freezer+20-trap+metering (2.5h) · D6 HUD table+90sec+evidence (3.5h) · D7 fresh-clone+Loom+README (2h).
Drop ladder: rerank→advisory if no corpus by D3 · guard→regex+gliclass if Qwen parse flaky hr2 · prewarm→Serverless-only if Docker >2h · goldens 30→20 min (never below 20).

## What changed vs v1 (PLAN/ARCHITECTURE deltas)

- D4 starvation flood demo CUT → `queue_wait p50/p95` metric + `Retry-After` respect only.
- D6 cockpit CUT → 1 static table + ring buffer; no expand/CVE-sim chrome.
- Rerank in verdict path GATED on n≥300 corpus; else advisory log.
- PII-forward path DELETED; secrets/PII always BLOCK+redact.
- Added: cost-vs-random ledger, WORM+schema-identity, cold-start brief+simulator (the 3 moat features).
- `BUILD_RULES.md` §2 (SIE-first) + §5 (file ownership) unchanged and binding.
