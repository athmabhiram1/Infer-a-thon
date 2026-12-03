# Literature Review (Merged) — BlastRadius Gate vs Alternatives for Infer-a-Thon Track 2 Win

**Topic:** Can a BlastRadius Gate (pre-merge diff + pre-tool-call deterministic policy gate with blast-radius actions) win Infer-a-Thon Track 2 (engineering work: coding, testing, SRE, migrations) on small open models + Superlinked SIE, vs alternatives (SIE native, SonarQube AI Assurance, Endor/Arcjet/Microsoft AGT, vLLM Semantic Router / RouteLLM, codex-gate/diffgate)?

**Angles merged:**
- (A) Academic angle — as described in merger brief only: SWE-bench lineage, SWE-Gate 34.3% HFR, reward hacking contested 63%, GuardFall L4, RouteLLM contested, quality-gates circularity. Full academic review text + source-table were NOT transmitted to merger (not on disk at merge time). Nothing from angle A is cited below as a verified source; brief-stated claims are flagged `source pending`.
- (B) Industry angle — fully merged from `review-industry.md` + `source-table-industry.md` (18 queries + 11 primary fetches, 2026-12-03, 27 entries, L3–L5).

**Merger rule followed:** Do NOT invent sources. Do NOT suppress contradictions. Verified rows use only industry sources (#1–#27). Academic claims are preserved as open questions in §4–§5, not as resolved facts.

---

## 1. Search strategy (PRISMA-style, per angle)

### Angle B — Industry (verbatim queries preserved)

| Database / surface | Verbatim queries (excerpt; full list of 18 in §6) | Date | Filters / notes |
|---|---|---|---|
| websearch (general web) | `Superlinked SIE encode/score/extract/guard semantic router docs` | 2026-12-03 | Falsification-first; every vendor claim paired with contradiction-seeking query |
| websearch | `Superlinked staged router executor cold start starvation GitHub issue` | 2026-12-03 | Led to #1044 / #851 / #390 |
| websearch | `RouteLLM router failure over-block cold start cost lies` | 2026-12-03 | Contradiction-seeking |
| websearch | `semantic router over-blocking cost lies LLM routing benchmark critique` | 2026-12-03 | Contradiction-seeking |
| websearch | `Microsoft AGT agentic gatekeeper guardrails AI red team` | 2026-12-03 | Led to Periculo 15-vector red-team (L4) |
| websearch | `SonarQube AI assurance false positive over-block developer complaint` | 2026-12-03 | Contradiction-seeking |
| websearch + direct fetch | `Superlinked SIE decide guard operation GitHub`; `opendrs data routing Meta DRS dynamic routing`; `Geek Room hackathon judging criteria winners Vulcan Sunflower Terkini LumaSuri`; plus 9 more listed in §6 | 2026-12-03 | 11 primary doc/repo fetches (docs.superlinked.com, superlinked.com/models, sie#1044/#851/#390, cookbook/MODELS.md, Sonar docs, Endor/Arcjet docs, AGT README, vLLM blog, routellm README, AWS blog, gist pipeline, Geek Room pages) |
| Evidence levels | L5 = primary/official; L4 = independent measurement/red-team/benchmark; L3 = secondary/community | — | Applied per-row in source-table.md |

**Flow (Angle B, as reported):** Retrieved via 18 distinct queries → screened via 11 primary fetches + secondary corroboration → eligible = entries passing L3+ bar → **included = 27 entries (#1–#27)** covering SIE primitives, #1044, #851, #390, metering, cookbook swaps, opendrs negative result, Sonar, Endor/Arcjet/AGT, CodeOps, vSR, RouteLLM + 3 debunks, codex/diffgate, Geek Room criteria + winners + Infer-a-Thon timeline. Coverage check passes (see source-table.md footer).

### Angle A — Academic (brief-derived; verbatim topic strings, NOT a full query log)

Merger did NOT receive the academic review text or its query log. To satisfy the per-angle verbatim requirement without inventing queries, the only verbatim strings available are those in the merger brief itself:

| Database / surface | Verbatim topic strings from merger brief (paraphrase flag) | Date | Filters / notes |
|---|---|---|---|
| (not transmitted) | `SWE-bench lineage`; `SWE-Gate 34.3% HFR`; `reward hacking contested 63%`; `GuardFall L4`; `RouteLLM contested`; `quality gates circularity` | unknown to merger | Treat as search directions, NOT verified findings. Full PRISMA flow for angle A unknown — retrieving agent must supply: retrieved → screened → eligible → included counts + source-table with levels/URLs before these claims can be cited as evidence. |

**Flow (Angle A):** retrieved → screened → eligible → included = **unknown to merger (source-table absent)**. Claims preserved in §4 as `source pending`; they are NOT counted as verified support/contradiction.

---

## 2. Thematic synthesis (verified industry evidence + brief-stated academic themes)

### T1. The gate to build is #1044-shaped (industry-verified template)
Staged policy-set decisions behind `extract` — Stage-1 small classifier on every item, top-k (k=2–3) + unknown/edited → Stage-2 zero-shot reader, fitted fusion, ordered shedding ending in stage-1-only, gateway-composed (option B) so queue depth is the shedding signal [#3 L5]. BlastRadius delta: add blast-radius actions (block/alert/ask + redaction), per-decision metering, Track-2 engineering eval (patch-risk, not moderation precision). No new SIE primitive needed; `decide` 5th op + one-server-many-models is the enabler [#1–#2 L5].

Academic convergence (brief-stated, pending): SWE-bench lineage = the eval template to copy; SWE-Gate 34.3% HFR = the gate baseline to beat with precision@fixed-recall + p90-under-shed + unseen-policy + schema-identity acceptance (mirrors #1044 acceptance [#3]).

### T2. Two SIE failure modes dictate the demo architecture
Cold start [#4 L5]: GLiNER2.5-Decide 21.306s → 503 PROVISIONING (Retry-After:60); embed 25s, reranker/OCR ~4s, docling 11s; catalog headline ms = colocated GPU, NOT Cloud; `available ≠ loaded`. Starvation [#5 L5]: large GLiClass label-group waits minutes under mixed load; #806 merged-but-disabled, #656 pending qual, TF32 shape interaction (0.0146 vs 0.000003), #390 still open. Design answer = pre-warm + readiness surface + guard-pool isolation + bounded batch + shed-to-stage-1-with-flag (exactly #1044 shedding).

### T3. Cost and swap honesty wins judges; vendor percentages lose
Serverless metering is per-call, no idle bill, but list prices ≠ savings [#6 L5]; "near three-quarters" saving is vendor-adjacent L3, workload-dependent [#6 L4-context]. RouteLLM 85%-at-95%-GPT-4 claim [#19 L5] collapses on three independent L4 debunks: LiteLLM 47.5–58.2% saving at 46.8–48.2% win (<50% = net loss), complexity_router ≈ shuffled [#20]; 6 routers × 14 settings none beats cost-matched random [#21]; 2×–98% range = %easy-traffic artifact; 90%-hard agent traffic saves ~nothing + hop [#22]. Cookbook swaps prove threshold-coupling: reranker/embedding/GLiNER/LLM/OCR/SAM swaps all break fixed thresholds/parsers; guard swap did-not-run (format mismatch) [#7 L5]. Lesson: ship per-model thresholds + own-traffic math vs cost-matched random + rework cost; never quote 85%.

Academic convergence (brief-stated, pending): `reward hacking contested 63%` and `RouteLLM contested` point the same way — realized-cost + quality + rework baselines required; `GuardFall L4` (pending verification) would be the complementary independent-measurement anchor.

### T4. Position AGAINST Sonar/Endor/Arcjet/AGT as complement, not rip-and-replace
- Sonar AI Assurance [#9 L5]: label + qualified gate + badge; `Sonar way for agentic AI` 6 conditions new-code-only (reliability Low+, security Low+, maintainability Medium+, deps Low+, ≥80% coverage, ≤3% dup); deps skipped without Advanced Security; Community = main-branch-only (post-merge). Fails: FP erosion [#11 L4], 80%-coverage week-1 over-block, clean-tested-wrong-base passes, legacy main debt passes [#10 L4]. Positioning: deterministic blast-radius pre-merge block (secret/injection/risky-dep/PII + redact) complements Sonar SAST; Gate blocks, Sonar verifies.
- Endor [#12 L5] / Arcjet [#13 L5] / AGT [#14 L5]: deterministic pre-exec hooks + policy-as-code are the pattern to copy (deny-before-exec, Block/Alert/Ask, `govern()` + 992 tests + OWASP/NIST/EU mappings). But: Endor admits pattern-not-effect bypass; Arcjet marketing vs fails-closed wrapper reality; AGT red-team finds 15 bypasses incl. fail-open, mocked grade, homoglyph, in-mem audit loss, DID spoof, TTL replay, batch/runtime split [#15 L4]. Fix list to demo: fail-closed, unicode normalization, external WORM audit sink, container isolation (AGT is same-process middleware [#14]).
- CodeOps [#16 L5 + #17 L5/L3]: AWS gated pipeline (post-merge backstops + admitted tests + T3 human approval) is canonical; Azure diff→Codex (`--sandbox read-only`) is the reusable YAML. Practitioner rule + academic circularity theme converge: LLM opinion advises, deterministic policy blocks — never let a model grade its own homework into the merge gate [#17, #23–#24].

### T5. What Track 2 judges reward (Geek Room evidence)
Bifrost winners vulcan 🥇 / Sunflower 🥈 / felix felicis 🥉 (live YouTube final) [#25 L3]; WhereFam won Pears 100+ projects on privacy/serverless p2p [#26 L3]; judging example 20% presentation / 30% technical + viability remainder [#25 L3]; Infer-a-Thon Track 2 = coding/testing/SRE/migrations, 5 Dec problems → 5–11 build → 12 mentor/eval → 14–15 top-5 → 20 finals, small open models + SIE + cookbook [#27 L3/L5]. Win plan: 30% technical (live pre-warmed SIE calls + shed demo + eval with random baseline), 20% presentation (3-min block-secret/injection/risky-dep + reason + redact + audit), viability (Sonar/Endor-compatible, own-traffic pricing slide). `Terkini/LumaSuri` unverified — do NOT present as past winners [#25].

---

## 3. Gaps (what neither angle closes — build or verify before finals)

1. **Academic verification gap (merger limitation):** SWE-Gate 34.3% HFR figure, 63% reward-hacking contestation, GuardFall L4 result, and quality-gate circularity formalization need URLs + levels + stance before citation. Retrieving agent must supply the academic source-table.
2. **opendrs/Meta DRS:** negative result — no credible AI inference gate found; only Open/R network routing [#8]. Drop from deck or mark non-comparable.
3. **Terkini / LumaSuri:** no primary winner record; treat as unverified/track-local or pending 20 Dec finals [#25].
4. **Starvation qualification:** #390 open; #656 mixed-load L4 qual + GPU diag pending [#5]. Gate must re-run `why_sie` burst/kill diagnostics live (cookbook [#7]).
5. **Swap re-tuning burden:** every small-model swap needs threshold/parser/score-scale re-tune [#7]; Gate must ship per-model config + eval, including guard-format non-drop-in.
6. **Sonar Community trap:** main-only analysis = post-merge visibility; need Developer+ for PR block-merge [#9]. Budget this.
7. **AGT hardening:** 15 bypass fixes (external PKI, fail-closed, local PII scrub, WORM sink, gVisor/Kata) are build work, not slides [#15].
8. **Router overhead accounting:** vSR admits cold-start inflation + tool-bloat accuracy crash [#18]; Gate must measure router hop separately.

---

## 4. Build list for Track 2 win (merged)

1. Implement Gate as SIE `extract` staged model per #1044 (Stage-1 gliclass + Stage-2 reader + fusion + shedding), policies as config.
2. Pre-warm all demo models; show `/v1/models` state + warmup script; never cold-call on stage (#851).
3. Isolate guard pool; enable bounded-batch thinking (#806/#656); demo shed under burst (#390/#1044).
4. Meter per decision (tokens + ms + $); present own-traffic savings vs cost-matched random, NOT 85%.
5. Pair with Sonar QG (Developer+ PR decoration, block-merge) + Endor/Arcjet pre-exec deny; Gate owns blast-radius reasons.
6. Fail-closed, normalize unicode, external audit, container isolation — demo the AGT bypasses closed.
7. Eval: precision@fixed-recall vs zero-shot-everything vs classifier-alone + p90 under shed + policy-absent-no-retrain + schema-identity (+ SWE-bench-style patch-risk once academic table lands).

---

## 5. Queries executed (industry verbatim; academic pending)

1. Superlinked SIE encode/score/extract/guard semantic router docs
2. Superlinked staged router executor cold start starvation GitHub issue
3. Superlinked cookbook RAG router guardrails metering
4. Meta DRS opendrs open source
5. SonarQube AI assurance code quality gate
6. Endor Labs Arcjet Microsoft AGT AI guardrails code security
7. vLLM router RouteLLM LLM routing cost quality
8. codex-gate diffgate LLM code review gate GitHub
9. RouteLLM router failure over-block cold start cost lies
10. vLLM semantic router cold start latency overhead failure
11. Superlinked SIE metering guardrails decide operation pricing
12. Microsoft AGT agentic gatekeeper guardrails AI red team
13. AI CodeOps LLM code review gate DevOps pipeline
14. Geek Room hackathon judging criteria winners Vulcan Sunflower Terkini LumaSuri
15. SonarQube AI assurance false positive over-block developer complaint
16. semantic router over-blocking cost lies LLM routing benchmark critique
17. Superlinked SIE decide guard operation GitHub
18. opendrs data routing Meta DRS dynamic routing (+ Infer-a-Thon Track 2, Pears WhereFam, guarded-agent cookbook follow-ups)
