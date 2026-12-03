# Industry / Practical Review — BlastRadius Gate vs Alternatives for Infer-a-Thon Track 2 Win

**Scope:** INDUSTRY ONLY. No academic theory. Covers: Superlinked SIE (encode/score/extract/guard+decide, #1044 staged router, #851 cold-start, #390 starvation, metering, guardrails), cookbook recipes, opendrs/Meta DRS, SonarQube AI Assurance, Endor / Arcjet / Microsoft AGT, AI CodeOps patterns, vLLM Semantic Router, RouteLLM, codex-gate/diffgate, Geek Room judging + winners (vulcan/Sunflower/Terkini/LumaSuri, Pears WhereFam).

**Method:** 18 distinct websearch queries + 11 primary doc/repo fetches (2026-12-03). Falsification-first: every vendor cost/latency/safety claim is paired with its contradiction. No suppressed disagreements — failures listed in §7.

**Evidence levels used:**
- L5 = primary/official (vendor docs, repo README, issue, model catalog)
- L4 = independent technical measurement (benchmark, red-team repro, practitioner benchmark)
- L3 = secondary/community (press, LinkedIn/Luma announcements, marketplace listings)

---

## 1. Superlinked SIE primitives — what BlastRadius Gate actually reuses

SIE exposes 4 documented primitives + 1 code-level 5th operation [L5]:

- `encode` — text/image → vectors for search/RAG
- `score` — rerank query-document pairs
- `extract` — entities/structured data (GLiNER, OCR, speech)
- `generate` — text generation on self-hosted open LLMs
- `decide` — 5th op visible in `sie_server/api/decisions.py`, surfaced in SIE-vs-vLLM blog as `decide` alongside the four above [L5: superlinked.com/docs, superlinked.com/blog/sie-vs-vllm-multi-model-workloads].

Key architectural claim relevant to Track 2 [L5]:
> One SIE server serves every model the agent calls (embedding, reranker, guard, extractor, LLM) behind one API; vLLM serves one model per server (`--gpu-memory-utilization` split by hand, sleep-mode opt-in).

**Implication for BlastRadius Gate:** Gate can call small classifier + guard + reranker + LLM from one endpoint without N sidecars. But it inherits SIE lifecycle semantics (LRU eviction, pool separation, cold load 503) — see §7.

150+ models out of the box, CI-checked quality/latency targets, same Docker laptop→K8s [L5: superlinked.com/docs]. Model catalog lists per-task price + benchmark (e.g. Qwen3-Reranker-4B 0.697 AskUbuntu nDCG@10, 55ms/query, $0.0425/1M tokens; Qwen3-Embedding-4B 0.602 mean nDCG@10, $0.06/1M; Qwen3Guard-Gen-4B ToxicChat, $0.05 in/$0.75 out per 1M; bge-m3 $0.0377/1M) [L5: superlinked.com/models].

## 2. #1044 — staged policy-set decisions behind `extract` (the closest prior art to BlastRadius Gate)

Fetch of `superlinked/sie#1044` returns proposal: *"staged policy-set decisions behind extract (cheap first stage on every item, zero-shot reader on the few it routes)"* [L5].

Design:
1. Stage 1 (every item): small classifier → P(policy) for trained policies, 1 short forward.
2. Routing: top-k (k=2-3) + any unknown/edited policy → Stage 2. Cutoff + k are profile-owned.
3. Stage 2 (routed only): zero-shot reader over (policy, item) pair, policy-first layout for prefix-cache reuse (readout = `max_new_tokens:1`, `token_ids_logprob` over option tokens — same as `SGLangDecisionAdapter`).
4. Fusion: fitted combiner → calibrated P(policy); per-level fusion/threshold.
5. Shedding: ordered shedding levels ending in stage-1-only; when Stage-2 saturated → higher cutoff, flag `first` vs `routed` in metadata. When Stage-2 unavailable → stage-1-only.

Fits current design: **no new primitive**, `extract(labels=...)` or typed boolean `output_schema`, schema-identical response. Open question: where Stage-2 runs (A: one worker both stages / B: gateway composes / C: adapter calls in-cluster). Author recommends **B** (gateway sees per-pool queue depth = shedding signal) [L5].

Measured constraints cited in proposal [L5, public image v0.11.3-cuda13-sglang-cu130]:
- L4 1-item p50 115ms, 23 items/s saturated; A100-40GB p50 54ms, 50-51 items/s (KnowLine-4B, 8-128 word synthetic, 4 labels).
- Policy-first vs message-first matters: Qwen3-Reranker yes/no cached-prefix 23.6→8.0ms on H100; KnowLine message-first cannot share prefix (`--disable-radix-cache`).
- Tiny-row limits: sidecar 12-item batch cap, token budget 16k — 10-token items use <1%; hybrid Gated DeltaNet reserves recurrent slots (Qwen3.5-9B: 46 max_running with radix cache, 232 without); `--mamba-ssm-dtype bfloat16` doubles limit but shifts probabilities up to 0.053 on L4.

**Verdict:** #1044 IS the industry template BlastRadius Gate should copy/extend. Delta for Track 2: add blast-radius action (block/alert/ask + redaction), metering per decision, and Track-2 engineering eval (SWE-bench-style patch risk, not just moderation precision).

## 3. Cold start (#851) and starvation (#390) — the two SIE failure modes Gate must design around

### 3.1 #851 — Cloud first-use: 21s before `503 PROVISIONING` [L5: superlinked/sie#851]

Observed 2026-10-25 UTC against `api.superlinked.com` (v0.10.1):
- `fastino/GLiNER2.5-Decide` 1 choice question: **21.306s wait → 503 PROVISIONING, Retry-After:60**. Later same request 233-244ms (7.6-10.6ms inference).
- Qwen3-Embedding-4B 2 texts: 25.192s first, 563-783ms after. Reranker-4B: 3.971s → 295-372ms. GLM-OCR: 4.0s → 287-392ms. docling 1-page PDF: 11.366s → 391-419ms.
- Model page headline (13.1ms/msg for GLiNER2.5-Decide) is colocated GPU benchmark, NOT Cloud request latency. `/v1/models` showed `state:available, loaded:false` — catalogued ≠ ready.
- Provisioning documented + expected (`/docs/cloud/sie-relay#retry-while-capacity-starts`); #293/#688/#698 already improved messages. #851 asks: shorten wait-before-refusal, distinguish loaded/starting, clarify Retry-After semantics.

**Gate consequence:** first-use in demo/hackathon judging = Not Available unless model pre-warmed. BlastRadius Gate MUST pre-warm + show readiness state; do not put cold path on critical demo path.

### 3.2 #390 — GLiClass large label-group starvation under mixed load [L5: superlinked/sie#390]

Large separate-label-group requests can wait **minutes in queue** under mixed load. Follow-ups: #806 opt-in bounded batch progress (merged, disabled in shipped profiles), #656 pack over-budget turns FIFO (updated, 401 CPU controls pass, mixed-load L4 qual pending), #825 `SIE_DISABLE_TF32=1` startup flag. TF32 sensitivity shown: TF32-on max class-prob diff 0.0146 across shapes vs 0.000003 off — batch-shape + precision interaction, not just scheduler. Original 80-comparison conjunction still FAILED; #390 stays open pending qualification.

**Gate consequence:** fairness/starvation is real for decision models with many labels. BlastRadius Gate must bound batch, isolate guard pool from bulk encode/score traffic, and shed (stage-1-only + flag) rather than queue past deadline — exactly #1044 shedding levels.

## 4. Metering + guardrails (SIE Serverless)

Metering is per-call at list prices, no idle-GPU bill [L5: superlinked.com, agenticindex]:
- Entry e.g. $0.06/1M tokens (embed class); guardrails 3 models from $0.0929/1M (gliguard-300M) to $0.15 in/$0.60 out (granite-guardian-3.0-2b); Qwen3Guard-4B $0.05 in/$0.75 out; PII-redact composed (gliner_multi_pii + NuNER_Zero) $0.08/1M, 61ms/doc; rerank $0.017-0.0425/1M; OCR $0.14 in/$1.37 out per 1M or $0.25/1k images; speech $0.00075/audio-min.
- Claim "saving near three-quarters" vs self-hosted idle-GPU is vendor-adjacent [L3: islandmountain blog]; depends on working set + headcount, not list price alone [L4: managed-vs-private inference analysis].

Guardrails catalog [L5: superlinked.com/models]:
- `Qwen/Qwen3Guard-Gen-4B` (safety verdict + categories), `fastino/gliguard-llmguardrails-300M` (0.576 ToxicChat F1), `ibm-granite/granite-guardian-3.0-2b` (0.247 ToxicChat F1 — notably low), plus `Qwen3Guard-Gen-0.6B` for shared-GPU recipe, `superlinked/pii-redact` composition.
- Cookbook swap note: Qwen3Guard-4B vs granite-guardian-2b **did not run — not drop-in** (Yes/No vs "Safety:..." format) [L5: cookbook/MODELS.md]. Guard swap is NOT free.

## 5. Cookbook recipes — copy-paste starting points for Track 2

`cookbook/MODELS.md` [L5]: every recipe's `rules.yaml` model id, SIE call, license, image, recipes. Agentic subset also calls Claude via Anthropic API (own key, not SIE).

Directly reusable for BlastRadius Gate / Track 2 (engineering work):
- `route_coding_tasks_to_open_models_first` (GLM-5.3-Flash / Qwen3.8-27B + GLiNER2.5-Decide) — model routing for coding.
- `fix_laptop_compliance_with_guarded_agent` — guarded agent pattern.
- `screen_assistant_prompts` (Qwen3Guard-Gen-4B), `triage_reported_phishing`, `route_customer_emails`, `redact_logs_before_sharing` / `redact_documents_with_log` (pii-redact), `match_alerts_to_runbooks`, `flag_unusual_logs_and_investigate`, `diagnose_high_bill_complaints`, `find_detection_gaps` (relex), `check_citations_against_sources`.
- `why_sie/` diagnostics: `measure_cold_starts_and_bursts`, `pack_five_models_on_one_gpu`, `serve_more_models_than_fit`, `share_one_gpu_between_two_sglang_models`, `find_when_a_gpu_pays_off`, `kill_a_worker_under_load` — run these to prove cold-start/burst claims live.

Swap results (31 Oct–4 Nov 2026, SIE Serverless) [L5] — falsification gold:
- Reranker-4B→0.6B: clearly worse where many close candidates compete; scores crowd near 1.0, `min_score`/margins break.
- Embedding-4B→0.6B/arctic: breaks fixed cosine thresholds (5→17-19 groups).
- GLiNER2-large→base: 0/10 forms pass on fill_work_order; misses allergy conflict.
- Qwen3.8-27B→Qwen3.5-4B: same on simple returns/postmortem, weaker where quotes checked (6/8, 4/10 claims).
- OCR-3-4B→GLM-OCR: table layout breaks parser, loses every field on invoice/PO; invents receipt from blurred photo. → OCR swap is parser-coupled.
- SAM3→grounding-dino/owlv2: misses every missing bolt — thresholds set on SAM3 scores do not transfer.

**Lesson:** small-model swaps are NOT neutral; thresholds, parsers, score scales must be re-tuned. BlastRadius Gate must ship per-model thresholds + eval, not just model id.

## 6. opendrs / Meta DRS — negative result (do NOT cite as alternative)

Searches for `opendrs`, `Meta DRS open source data routing` return only: Open/R (Meta network routing for paths, not LLM gating), OpenMetadata, OSRM, DSR wireless protocol [L5/L3]. No credible "opendrs/Meta DRS" AI inference gate found. Closest Meta infra (Open/R) is L3-network, irrelevant to per-diff blast-radius decisions. **Recommendation: drop opendrs/Meta DRS from Track 2 deck or mark as non-comparable; citing it as LLM-gate alternative will fail judge scrutiny.**

## 7. SonarQube AI Assurance — the enterprise gate to beat/partner

SonarQube AI Code Assurance = project label (Contains AI code) + qualified quality gate + status badge. No LLM review in gate itself [L5: docs.sonarsource.com].

Built-in `Sonar way for agentic AI` (replaces legacy `Sonar way for AI Code`) [L5 + L4 Anchor Sprint write-up Sep 2026]:
- 6 conditions, all on **new code only**: no new reliability (Low+), no new security (Low+), no new maintainability (Medium+), no new dependency risks (Low+), ≥80% coverage on new code, ≤3% duplication.
- Dependency condition needs Advanced Security subscription else skipped (greyed out).
- AI CodeFix (Enterprise/DC only, select Java/JS/TS/Python/HTML/CSS/C#/C++ rules, model via Sonar-hosted/OpenAI/Azure/Bedrock/self-hosted Ollama/vLLM, fully self-hosted possible) + Remediation Agent (separate sub, Cloud + Server 2026.5 LTA) + Gitar (separate AI reviewer). Suggested fix is itself AI code → must re-pass gate.
- Free Community Build analyses main branch only, no PR analysis → gate sees AI code after merge. Need Developer+ for PR decoration + block-merge.

Why AI gate differs: NYU 2021 (~40% of 1,689 Copilot completions vulnerable on security-sensitive prompts) + Stanford 2022 (assisted users less secure but more confident) — both on 2021-22 models, deliberately sensitive prompts [L4 cited via Sonar docs]. Direction still cited in 2026, magnitude not transferable.

**Where it fails (contradiction-seeking):**
- False-positive cost: Sonar's own blog "False positives are our enemies" + community reports (React duplicates/coverage FP, StackOverflow FP semantics) erode trust [L4/L3]. Over-block → 80% coverage bar fails many AI PRs week 1; teams must copy gate + lower bar then raise [L4].
- Semantic blind spot: clean, tested SST-on-wrong-base passes every condition; business-logic wrongness needs human [L4]. New-code-only → legacy AI debt on main passes [L5].
- BlastRadius Gate edge: pre-merge diff-level block with policy reasons (secret, injection, risky dep, PII) + auto-redact/suggest, complements Sonar's rule gate rather than replacing SAST.

## 8. Endor / Arcjet / Microsoft AGT — runtime governance

### Endor Labs Coding Agent Governance [L5: docs.endorlabs.com/agent-governance]
Deterministic control point via native hooks: allow/block/audit before execute. Policy = blocklists/allowlists over shell, file access, MCP tool calls; Block / Alert / Ask Permission; skill discovery + Endor Score; secure-coding checks via Endor intelligence. Deny tells agent not to work around block. **Limitation admitted:** policies match commands/patterns not end effect → same result via another form can succeed; Cursor `preToolUse` only allow/deny so Ask→deny [L5]. Does not require EDR agent.

### Arcjet [L5: docs.arcjet.com + arcjet.com/blog]
SDK (`arcjet`, `@arcjet/guard`) for HTTP routes + custom agents + hooks for Claude Code/Copilot/Cursor/Codex. Rules: Shield, detectBot, detectPromptInjection, sensitiveInfo (Rampart backend), rate limits. Guard pattern: `arcjet.guard({label, metadata, rules:[piRule(content)]})`; `DENY` or `hasFailedOpen()` → return placeholder. Fails-closed wrapper by default; denies text >128 KiB [L5 code samples]. Shortlist framing ("top AI agent security 2026") is vendor marketing [L3].

### Microsoft Agent Governance Toolkit (AGT) [L5: github.com/microsoft/agent-governance-toolkit]
`pip install agent-governance-toolkit[full]`; `govern(tool, policy.yaml)` → every call checked/logged, `GovernanceDenied` on block; `AgentControl` API, 5 language SDKs, 10 formal RFC2119 specs, 992 conformance tests, OWASP Agentic Top10/NIST/EU AI Act/SOC2 mappings. Intercepts tool calls in app middleware: disallowed = structurally impossible (not a prompt request) [L5 README]. Production note: same-process middleware, NOT OS isolation — run each agent in separate container [L5].

**Red-team contradiction [L4: Periculo 2026-09-18, 15 bypass vectors; corroborated L4 Clarion Street/Aaron Fulkerson]:**
V1 import-only Governed status (no-op without policy), V2 fail-open on policy-engine unreachable, V3 mocked compliance grade, V4 CMVK PII leak to superior LLM, V5 regex homoglyph bypass (Cyrillic а), V6 in-memory hash-chain audit lost on restart, V7 hardcoded SupplyChainGuard misses typosquat, V8 single Trust Registry DID spoof (300→950), V9 .NET symmetric-key forgery, V10 TTL replay, V11 bytecode-hash bypass via inspect/importlib hook, V12 CompositeReward hacking, V13 unauth metrics endpoint, V14 loopback-only forces insecure proxies, V15 batch-vs-runtime fragmentation. Author still calls AGT massive step over nothing but governance-framework-not-sandbox; fix list: external PKI, fail-closed, local PII scrub, WORM audit sink, gVisor/Kata [L4].

**Gate takeaway:** copy Endor/Arcjet determinism (deny before exec) + AGT policy-as-code, but default fail-closed, normalize unicode, persist audit externally, isolate runtime — and demo the bypasses you close.

## 9. AI CodeOps — gated review pipeline pattern

AWS canonical [L5: aws.amazon.com/blogs/devops gated review pipeline for AI coding agents]: post-merge CodePipeline re-runs backstop gates, admits generated tests, T3 human approval before deploy, Athena/QuickSight delivery metrics. Azure DevOps pattern [L5 gist + L3 medium/reddit]: diff PR branch vs target → prompt + diff → Codex CLI (`--sandbox read-only`, low reasoning) → attachment/summary. Practitioner warning [L3 dev.to]: "AI review should never be a merge gate; colleague not bouncer."

BlastRadius Gate positioning: deterministic blast-radius checks ARE the merge gate (like Sonar QG), LLM reviewer is advisor (like Gitar/Codex). Do not let LLM opinion alone block merge — gate on verifiable policy hits.

## 10. vLLM Semantic Router (vSR)

Open-source intent-aware routing for vLLM [L5: vllm.ai/blog/2025-09-11 + github vllm-project/semantic-router]: ModernBERT classifier → fast-path vs Chain-of-Thought reasoning mode; Rust/Candle engine; K8s+Envoy ext_proc; trials ~+10% acc, ~-50% latency/tokens (business/econ >20%) [L5 vendor trial]. Challenges admitted [L5]: unlimited reasoning inflates cold-start/latency; needs TTFT/p95 SLOs + mid-inference adaptation; tool-catalog bloat crushes accuracy → pre-filter tools. Roadmap v0.1: ExtProc modularity, semantic cache, multi-factor logic, CLI/benchmark suite, Envoy/GIE/llm-d, dashboards/policy cookbook [L5]. Vision paper: Workload-Router-Pool, energy as composable objective [L4 arxiv 2603.21354].

**Failure mode:** classifier + extra hop adds latency; reasoning-budget misconfig = simple queries over-consume, critical under-reasoned. Gate must measure router overhead separately from model saving.

## 11. RouteLLM — cost router + its debunking

RouteLLM framework [L5: github lm-sys/routellm + paper 2406.18665]: MF / SW-ranking / BERT / causal-LLM / random; `router-mf-<threshold>` model field; threshold calibrated for target % strong calls on Chatbot Arena (e.g. 0.11593 for 50% GPT-4). Claims: up to 85% cost cut at 95% GPT-4 MT-Bench, >40% cheaper than commercial [L5].

**Contradictions (sought, found):**
- LiteLLM auto-routing benchmark, 300 prompts blinded pairwise [L4]: semantic router 47.5-58.2% saving at 46.8-48.2% win vs flagship (below 50% = net quality loss); `complexity_router` no better than shuffled control; middle tier useless on same-family ladder; thinking tokens explain gap (flash 981k vs flagship 582k thinking tokens → 4× list-price → 2.7× realized) [L4].
- "Dynamic LLM Routers Often Misguided" 6 commercial routers × 14 settings [L4 arxiv 2610.02762]: none beats random between two well-chosen models at matched cost; Pareto-on-realized-cost rewards escalating moderate queries, short queries, source-over-difficulty; semantic-matching edge largely accuracy-hacking.
- "Your LLM router is probably losing to baseline" [L4 proofoftech] + State of Routers 2026 [L4 pakodas]: 2× (RouteLLM) to 98% (FrugalGPT cascades) depends on % genuinely-easy traffic; 80%-cheaper call that triples failure/human review loses money; agent-planning 90%-hard traffic saves ~nothing + hop.
- Calibration fragility: Arena-calibrated threshold ≠ prod mix; must recalibrate on own queries [L5 RouteLLM docs themselves].

**Gate lesson:** never quote 85% without own traffic mix + quality + rework cost. Ship threshold calibration + cost-matched random baseline in eval.

## 12. codex-gate / diffgate

- Codex Review Gate v2 / Adversarial Review marketplace actions [L3]: cost-gate Score 0/1-4/≥5 → standard/full/Codex sidecar lanes, Optimizer+Skeptic, synthesize, auto-fix ≤2 iters, structured report + PR comments.
- `quality-gate` topic: blocks TODOs/leaked secrets/sloppy commits/red CI before main [L3].
- "Don't let Claude grade its own homework: Codex PR review" [L3 towardsai]: Codex reviews diff vs stated intent, severity-ranked, LLM opinions into merge gate.
- Azure DevOps Codex-diff pipeline [L5 gist MrSimonC]: exact YAML for diff→Codex exec pattern above.

Gap BlastRadius fills: Codex/diffgate = LLM-opinion gate (variable, gameable); BlastRadius = deterministic policy gate with reasons + evidence. Best stack: BlastRadius blocks, Codex explains.

## 13. Geek Room judging + winners — what Track 2 judges reward

- Global AI Hackathon / Bifrost (Maxim AI) / Tavily tracks: winners **vulcan 🥇, Sunflower 🥈, felix felicis 🥉** (Bifrost track) final judged live on YouTube [L3 LinkedIn Geek Room + Suchismita Sahu posts]. Judging pack example (Hack Geek Room 1.0 Luma) [L3]: Presentation & Communication 20%, Technical Complexity & Execution 30%, Business Viability & Impact (remainder) — expect similar for Infer-a-Thon; confirm on Luma page.
- Pears Global Hackathon (Geek Room, 100+ projects): winner **WhereFam** — peer-to-peer location, no servers/no tracking, private sharing on Pear Runtime [L3 X Pears_p2p + Instagram + Luma 9mqll98a].
- Infer-a-Thon with Superlinked [L5/L3: geekroom-mu.vercel.app/event/infer-a-thon + Luma f7ef30j2]: global virtual; Track 1 Agentic Businesses in India (WhatsApp follow-ups, multilingual docs); **Track 2 engineering work: coding, testing, SRE, migrations**. Timeline: problem statements 5 Dec, build 5-11 Dec, mentoring/eval 12 Dec, top-5 per track 14-15 Dec, finals + winners 20 Dec. Stack: agents that retrieve/reason/act on small open models + SIE; cookbook early.
- Names `Terkini / LumaSuri` in brief: no primary Geek Room winner record found in sweep — treat as unverified/track-local or pending 20 Dec finals; do NOT present as past winners without citation. `vulcan/Sunflower` = verified past Bifrost-track winners; `WhereFam` = verified Pears winner (privacy/serverless angle judges loved).

**Win plan for Track 2:** optimize for 30% technical execution (live SIE calls, pre-warmed, shedding demo, eval numbers with baselines) + 20% presentation (blast-radius story in 3 min: block secret/injection/risky-dep live, show reason + redact + audit) + viability (Sonar/Endor-compatible, not rip-and-replace; Serverless pricing slide with own-traffic math, not 85% cliché).

---

## 14. BlastRadius Gate vs alternatives — summary matrix

| Dimension | BlastRadius Gate (proposed) | SIE native (encode/score/extract/decide + #1044) | SonarQube AI Assurance | Endor / Arcjet / AGT | vLLM Router / RouteLLM | codex-gate/diffgate |
|---|---|---|---|---|---|---|
| Decision point | Pre-merge diff + pre-tool-call | Per-item extract/decide | PR new-code gate | Pre-exec hook/guard | Per-query model pick | PR diff LLM review |
| Determinism | Deterministic policy + calibrated scores | Deterministic adapter + fusion | Deterministic rules | Deterministic (Endor/Arcjet/AGT-kernel) | Probabilistic classifier | Non-deterministic LLM |
| Cold start | Pre-warm + readiness + stage-1 fallback (addresses #851) | 21s PROVISIONING risk if cold [L5] | N/A (static) | Local hook, no GPU cold | Extra hop + budget risk | API latency |
| Starvation | Bounded batch + pool isolate + shed (#390/#1044) | Open issue, opt-in fixes only | N/A | Pattern-match bypass risk | Queue + misroute risk | N/A |
| Cost truth | Own-traffic eval + random baseline | List-price metering, no idle bill | License + Advanced Security for deps | Seat/policy overhead | 85% claim collapses w/o easy mix | Token + review cost |
| Over-block | Tuned thresholds + ask-permission lane | Threshold-coupled (see swaps) | 80% cov + FP friction | Regex/homoglyph, fragmentation | Misroute hard queries cheap | Hallucinated findings |
| Audit | External WORM sink (fix V6) | Request metadata first/routed | Issue + QG history | Merkle/in-memory (fix!) | Router logs | PR comments |
| Best use with Gate | — | Run Gate AS staged extract model | Gate blocks, Sonar verifies SAST | Gate calls guard pre-exec | Gate picks guard tier, not LLM quality | Gate blocks, Codex explains |

---

## 15. What to build for Track 2 win (industry-grounded)

1. Implement Gate as SIE `extract` staged model per #1044 (Stage-1 gliclass + Stage-2 reader + fusion + shedding), policies as config not payload.
2. Pre-warm all demo models; show `/v1/models` state + warmup script; never cold-call on stage.
3. Isolate guard pool; enable bounded-batch thinking (#806/#656); demo shed (route cutoff up, flag stage-1-only) under burst.
4. Meter per decision (tokens + ms + $ from catalog); present own-traffic savings vs cost-matched random, NOT vendor 85%.
5. Pair with Sonar QG (Developer+ PR decoration, block-merge) + Endor/Arcjet pre-exec deny; Gate owns blast-radius reasons.
6. Fail-closed, normalize unicode, external audit, container isolation — call out the 15 AGT bypasses you close.
7. Eval: precision@fixed-recall vs zero-shot-everything vs classifier-alone (per #1044 acceptance) + p90 under shed + policy-absent-no-retrain + schema-identity.

---

## Queries executed (18)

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
