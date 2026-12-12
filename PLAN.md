Historical planning document (2026-12-12): written before the build and kept as written. See README.md for current figures.

# BatonGate — BUILD PLAN (hallucination-proof, solo 7-day, Track 2)

Final project: SIE-native deterministic PR policy gate + explainer.
Scope: ONE slice — `diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
Stack: Python + FastAPI + Docker + SQLite + `sie-sdk`. No k8s. No web UI beyond 1 static HUD.

## Delivery status (2026-12-05)

The integrated offline test suite passed (`252 passed, 1 skipped`) after the
chunk-boundary and startup-readiness fixes. The approval token path, synchronous WORM append,
evidence verification, and CI verdict hook are implemented and covered by
offline tests. Metering receipts keep only approved numeric counters across
`/gate`, debug/WORM, and the standalone score demo. The `make up` health probe
targets the API on port 8000. These code checks do not complete the live gate.

The offline labeled replay reports `n=35`, precision `0.600`, recall `1.000`,
router precision `0.286`, PII recall `1.000`, jailbreak block rate `1.000`,
guard attack block rate `1.000`, and abstain rate `0.000`. These are synthetic
replay metrics; flagship win rate, cost-matched-random savings, production p95,
and cost/rework comparisons have not been measured.

One real SIE Serverless encode smoke succeeded on 2026-12-04 (`BAAI/bge-m3`,
1024 dimensions). That smoke reports no request trace, `served_by`, or cost.
One repeated live `/gate` request on 2026-12-05 returned `RED` with
`guard:error` / `guard_error` after 5545 ms (`evidence_id`
`ev_91c2c72ac3e6`). It is not a successful remote guard. Its three sanitized
call receipts report credits `1 + 2 + 1 = 4`, `served_by=local` for each,
no `upstream`, and `cost_usd=null`. Current source propagates rerank metering,
but this full gate still failed closed at the guard.
One live reranker `score()` request initially reached SIE but the old adapter
raised `TypeError` on `ScoreEntry` dictionaries. After the test-first adapter
fix, a corrected call succeeded with `served_by=local`, request ID
`01a24211-9cdd-7b42-b212-70698ce5d178`, and `credits_debited=1`. The response
had no `cost_usd` field; no dollar cost is inferred. The new
`scripts/sie_live_demo.py` proof also completed one live `score()` request with
`Qwen/Qwen3-Reranker-0.6B`: request ID
`01a24241-683a-7aa1-912f-8cf21abc8695`, `served_by=local`, and 1 credit. Its top
candidate scored `0.9994370937347412`; no USD cost was returned. This isolated
score call does not establish a successful full `/gate` run or a recorded demo
video.

Still pending: complete image/model revision pins and prewarm evidence. The
manifest records SDK `0.11.5`. Also pending are a successful live guard receipt,
a run bundle with measured warm-up and metering, a 20/20 exact metering sample,
fresh-clone startup timing, distinct reviewer credentials for the live SRE path,
demo video, and submission/admin confirmation. The local remediation path intentionally
remains YELLOW for safe requests: no target-tree
patch contract or independent candidate test/re-gate verifier exists, so the
planned YELLOW-to-GREEN beat is not available. Optional §6 features remain
deferred until the main live gate is green.

The current replay evaluation is synthetic. Do not report flagship win rate,
cost-matched-random savings, production p95, or frontier-only comparison without
new measured data. The #11560 result is a static finding in the fetched PR diff:
the new helper returns the parsed bearer parameter without checking it is
non-empty. The local exercise remains synthetic, and no live 200 is claimed.

## 0. Non-negotiable build rules (read before any code)

1. **Context7 gate:** before writing ANY code with FastAPI/Docker, query Context7 for that exact concept.
   - FastAPI lib: `/websites/fastapi_tiangolo` — query e.g. "POST gate endpoint with Pydantic validation and BackgroundTasks"
   - Docker Compose lib: `/docker/compose` — query e.g. "healthcheck depends_on service_healthy named volume"
   - Do NOT invent FastAPI/Docker syntax from memory. If Context7 + firecrawl docs disagree, firecrawl wins.
2. **Pinned SIE APIs only (from firecrawl-verified docs):**
   - `pip install sie-sdk` ; `from sie_sdk import SIEClient` ; `from sie_sdk.types import Item`
   - `client = SIEClient("http://localhost:8080")` (local) or `SIEClient()` with `SIE_API_KEY` (Serverless `https://api.superlinked.com`)
   - Methods: `client.encode(model, Item(text=...))`, `client.score(model, query, items)`, `client.extract(model, Item(...))`, `client.generate(...)`, `client.chat_completions(...)`
   - `remote="forbid"` sends `X-SIE-Remote: forbid` (never served remotely). No per-call remote option — client-level only.
   - Server: `docker run -p 8080:8080 -v sie-hf-cache:/app/.cache/huggingface ghcr.io/superlinked/sie-server:latest-cpu-default` (CPU) or `:latest-cuda12-default` with `--gpus all` (GPU). Models load on FIRST request. Cold 503 `PROVISIONING` + `Retry-After` is normal — pre-warm, never cold-call on demo.
3. **Pinned SIE model IDs — catalog snapshots: 42 models on 2026-12-04 and 55 on 2026-12-05 via GET /v1/models. The latter validates `evals/sie_models_live.json`; all 11 configured IDs resolve. `rules.yaml` is truth; this list mirrors it:**
   - `BAAI/bge-m3` (embed; `:multivector`/`:sparse` variants available for hybrid retrieval), rerank default `Qwen/Qwen3-Reranker-4B` (Serverless-verified), cheap alt `Qwen/Qwen3-Reranker-0.6B`
   - `fastino/gliner2-large-v1` (extract NER + PII labels; replaces absent urchade/gliner_multi-v2.1), `knowledgator/gliclass-instruct-large-v1.0` (classify; chunk client-side)
   - `fastino/GLiNER2.5-Decide` (typed decisions via `/v1/decisions`, never `extract`); NO `superlinked/pii-redact` on Serverless (PII via gliner2 labels)
   - `Qwen/Qwen3Guard-Gen-4B` via chat_completions user-msg-only (guard vote), `Qwen/Qwen3.5-4B` (narration only), remediation `Qwen/Qwen3.8-27B-FP8` (replaces absent GLM-5.3-Flash)
   - Thresholds live in `rules.yaml`, NEVER hardcoded. Changing threshold = product change, version it. Re-verify IDs if Serverless catalog changes (`scripts/check_model_ids.py`).
4. **Forbidden inventions (will fail review):**
   - No `client.route()`, `client.decide()`, `client.guard()` methods — they don't exist. Use encode/score/extract/generate only.
   - No SIE model IDs outside list above without `rules.yaml` change + eval re-run.
   - No model-authored gate verdict: the constrained SIE guard label is a signal; Python validates it, combines it with deterministic vetoes, and maps it to the final action/color. The separate narration model only writes summary text.
   - No cold Cloud call on demo path: `/gate` stays RED/503 until `/healthz` accepts a current-process receipt proving model-specific `wait_for_capacity` warmups for exactly `demo.prewarm_model_roles` (`embed` and `rerank_cheap_alt`). This receipt does not prove the active guard or 4B reranker are loaded; under the local CPU profile those roles remain unavailable, so `/gate` may still fail closed after prewarm.

## 1. Makefile targets (only entrypoints — from Context7 Docker pattern)

```
make up       # docker compose up (SIE + API + HUD), healthcheck-gated, sie-hf-cache volume
make demo     # offline local-policy simulation over 3 deterministic fixtures; not a live SIE gate
make verify   # freezer manifest check + 20-trap replay + metering 20/20 assert
make evidence # builds evidence/ bundle (evidence.md + timeline.png + manifest.json + ledger.jsonl)
make down     # compose down, keeps sie-hf-cache volume
```

`docker-compose.yml` pattern (Context7-verified): service with `healthcheck: test: ["CMD", ...]` + dependent with `depends_on: {dep: {condition: service_healthy}}` + top-level `volumes: sie-hf-cache:`.

## 2. 4-day order — HARD CUTOFF DEC 7 (solo; Nov 30 organizer mail sets Dec 7 submission)

Today is Dec 3. Some pages say Dec 5–11 build; the Nov 30 blast sets **Dec 7 submission,
Dec 12 mentoring, Dec 20 finals**. Treat **Dec 7 as the hard cutoff** until organizers
confirm otherwise in WhatsApp. Admin TODAY (Dec 3): open the *Problem Statements* doc
from the Nov 30 email and check demo/README rules; confirm the cutoff in WhatsApp;
activate $20 SIE Serverless credits at console.superlinked.com and check the On Serverless
filter for exact model IDs; push a working repo before Dec 5 (Kiro $20 RSVP form closes Dec 5).

CUT from v1 plan: starvation scheduler (`gateway/scheduler/fair.py`, `demo/starvation.py` —
gateway-infra demo, not a PR workflow); trufflehog (detect-secrets + bandit + gliner2 PII labels
cover it, no AGPL risk); NumPy/SQLite cosine storage for exemplars (no LanceDB); Ed25519 signing
unless spare time D4; eval 300+ diffs → **30–50 curated** (clean/secret-leak/broken-contract/
prompt-injection/low-history). Queue work replaced by `queue_wait p50/p95` metric + `Retry-After`.

**Real target (LOCKED): `fastapi/fastapi` pinned SHA in `targets/fastapi/` (submodule, not vendored).**
Large real-world Python repo (MIT, pushed Dec 2026, 16.8k PRs, pytest suite with <60s subsets, pure-Python install).
Run `cloc` locally and freeze the exact line count in `freezer/manifest.json` + `EVIDENCE.md` — do NOT cite a figure until measured.
Why FastAPI over pytest/kind/history: auth surface (`fastapi/security/*`: OAuth2, tokens, API keys)
gives the RED veto story real teeth; DI + OpenAPI generation give deep call-graphs; tests map 1:1
(`tests/test_security_*.py` ↔ `fastapi/security/*.py`). Runner-up `encode/httpx` (fast suite, real CVEs
as ground truth) if FastAPI CI proves slow — fails strict 50k LOC alone, pair only as fallback.
Rejected: flask/click (too small), textual (500MB clone), pydantic (Rust core), django (custom runner + DB matrix).
3 showcase diffs (verified live 2026-12-03 via GitHub API — re-verify before finals):
CLEAN `fastapi#16802` (merged; telemetry-test fix + 3-line lock change, ZERO `fastapi/` touch → AUTO-PASS.
Note: manual test-fix PR by a human, NOT a dependabot bump — say so);
RISKY `fastapi#11560` (OPEN feature PR, unmerged — disclose this; adds `OAuth2ClientCredentials` to
`fastapi/security/oauth2.py` (+95, tokenUrl + bearer-token validation) with 3 new security test files → VETO.
Do NOT claim client-secret exchange — the patch shows bearer validation only);
AMBIGUOUS `fastapi#16849`-BASED SYNTHETIC (real 24-package dependabot bump: 2-line manifest + 491-line lock churn;
we INJECT a secrets/symlink payload into a local replay to show what the gate catches → human review.
ALWAYS label the payload as injected — claiming the upstream PR contains it is instantly falsifiable via the Files tab).

- **Day 1 (Dec 3–4) — SIE wrapper & M1 triage.** Fix client adapter (chat_completions for
  Qwen3Guard; Item objects for score(); chunking + truncate flag for GLiClass);
  FastAPI `/gate`, `/healthz`, own `/v1/models/{id}/status`; AST caller graph,
  `pytest -k` runner, SQLite/JSONL metering (`result["request"]` + `X-SIE-Fallback-Error`).
- **Day 2 (Dec 4–5) — M2 freeze/leak + M3 vetoes + SRE lane core.** `freezer/manifest.json` SHA checks
  (`make verify`); bge-m3 cosine leak scan; detect-secrets, bandit, 128 KiB ceiling,
  Qwen3Guard-Gen-4B, GLiClass/GLiNER vetoes, hard budget cap; M4 readiness score
  (<70 RED, 70–89 YELLOW, ≥90 GREEN) + 15-line evidence pack.
  SRE lane (co-main, ~5h): `src/sre/dangling.py` + `evals/sre/webhook_deleted.json` fixture
  + inventory YAMLs + ≥20 trap tests; `src/gate/approval.py` single-use tokens (120s expiry);
  HUD SRE row + `X-BatonGate-Route`/`X-Approval-Token` headers; `EVIDENCE.md` evidence row.
  CUT if slipping: calibration PNG (keep CSV+lockfile), rerank corpus (stays advisory).
- **Day 3 (Dec 5–6) — Bounded remediation boundary & HUD.** A YELLOW result
  parks for human review. No remediation patch is applied, tested, or re-gated
  until a real target tree and independently verifiable candidate contract exist;
  static `ui/cockpit.html`; 30–50-case eval (frontier-only vs SIE-gated agent).
- **Day 4 (Dec 7) — Dry run, compliance, submit.** Fresh `git clone` <5min to 200 OK;
  LICENSE + THIRD-PARTY-NOTICES + "How AI was used"; 90-sec demo
  (GREEN → RED block → YELLOW held for human review; include YELLOW-to-GREEN only
  if candidate application, tests, and full re-gate are independently verified;
  keep a pre-recorded backup tab); submit before cutoff.

## 3. Done criteria per day (verifier, not vibes)

- D1: `curl /healthz` 200 OK + own `/v1/models/{id}/status` answers + 1 real diff
  end-to-end vs SIE Serverless with logged cost + served_by.
- D2: `make verify` catches tampered manifest/leak trap + replays the synthetic
  empty-Bearer guard exercise with `[REDACTED]` masking. Describe #11560 only as
  a static diff finding; never claim a live empty-Bearer response.
- D3: cart_total() YELLOW PR is parked for human review; no patch is applied and no
  YELLOW-to-GREEN re-gate is claimed without an independently verified candidate.
- D4: clean-clone smoke test passes; compliance checks green; demo video + repo submitted.

## 4. Eval (show, don't claim)

- 30–50 curated diffs (clean / secret-leak / broken-contract / prompt-injection / low-history) —
  downscoped from 300 for the Dec 7 cutoff; each with expected verdict + reason.
- Metrics: win-rate vs flagship, precision@80%-recall, p95, ASR replay (runnable subset),
  $/fix vs cost-matched random + rework cost.
- Ablation: router-only vs +freezer vs full agent loop. Full wins on trust, not just pass rate.
- Never quote 85% standalone. Quote own-traffic math + random baseline + rework.

## 5. Demo script (90s, one incident night — full script in docs/DEMO-SCRIPT.md)

Frame: "2:47 AM. Deploy window. Three tools already failed us tonight — the chatbot
gate that says everything looks fine, the linter gate that only knows taint rules,
and the autopilot agent that fixes things with no proof."

- 0:00 GREEN — fastapi#16802 (merged Sentry SDK 3.0.0 bump + telemetry test fix, +15/-6, YuriiMotov) → SHIP. Human test-fix PR, not a dependabot bump; zero core-logic risk, display/test-only callers.
  ("The linter gate would hold this for a coverage number. The call graph said safe.")
- 0:15 RED — fastapi#11560 (OPEN OAuth2ClientCredentials PR): STATIC finding in the fetched diff—the added helper returns the parsed bearer parameter without checking it is non-empty. Say exactly: "guard missing from fetched code." Discussion #15192 and fix #15220 provide sibling-helper history. Keep the local replay labeled synthetic; do not claim a live 200.
  Rerank flip OFF→ON changes top-1 and margin live on screen (figures read live from the ledger — never quote placeholders).
  ("The chatbot gate said 'looks fine' — fluent, wrong. The graph knew.")
- 0:35 YELLOW — `cart_total()` missing coverage → show the parked human-review
  result. Only show a YELLOW → GREEN transition if the agent applies a real patch,
  runs a non-placeholder test, and independently re-gates the exact candidate.
  ("A dashboard stops here. BatonGate keeps the handoff visible — with receipts.")
- 0:55 SRE — `webhook_deleted.yaml` dangling endpoint → RED → dry-run fix → single-use
  approval → GREEN. ("The outage the dashboard called healthy.")
- 1:15 PROOF — evidence card → Copy bundle → `make verify` same hashes.
- Close: *"Three tools failed us tonight. One gate held the handoff. Same diff, same answer, every run."*
- Backup: pre-recorded tab (`replay from 2 min ago, same job_id`) if live stalls.

## 6. Moat features (SECONDARY scope — build ONLY if the main gate is green)

These three differentiate BatonGate from Sonar/Endor/Arcjet/AI-CodeOps/routers, but each
is cuttable without harming the core verdict path. Rule: main gate (M1–M4 + demo + eval)
must be green first. If Day 3 ends and the core isn't green, ALL of §6 drops silently.

### M1. Cost-vs-random ledger + sampling proof (2–3h, only after eval exists)

- **What:** each decision logs observed `cost_usd` and `served_by` when present; model identity is not in the current receipt. Extend: tag each
  logged decision with `sample_cohort` (10% of GREEN auto-approvals get human re-review),
  then a nightly `scripts/replay_vs_random.py` reprints: `capture@10% vs random@10% vs
  human-only $`, AUC, `$/caught-bug`. Report realized cost, never headline percentages.
- **Why rivals can't copy fast:** Sonar/Endor/Arcjet log decisions but never prove economic win
  over random; RouteLLM-style cost claims collapse against matched-cost random baselines.
  Research: RouteLLM's own MT-Bench numbers use a GPT-4 judge that labeled the training data
  (circular — chriswirz.com review of RouteLLM); "Static Before Smart" (Nithin Kartik) shows
  only +0.756pp edge over a random baseline at the same strong-model fraction on GSM8K.
  Our ledger exists precisely to avoid that trap: beat random on YOUR traffic or admit it.
- **Trigger:** `eval/report_lane1.json` exists with ≥30 diffs. **Drop if:** behind schedule at D3 midnight — keep plain metered ledger, drop the random-replay.
- **Files:** `scripts/replay_vs_random.py` (NEW), `ledger/audit.jsonl` (add `sample_cohort`), `EVIDENCE.md` (one extra row).
- **Falsifier to respect:** if realized saving vs random is <5% at parity quality, report it as
  cost-neutral + safety win (per DECISION.md) — never quote a headline %.

### M2. WORM pack + schema-identity (2–3h, only after evidence pack passes)

- **What:** upgrade `evidence/DECISION_ID.json` with `$schema: batonGate/v1` + `policy_hash`
  (frozen `policy.yml` from the BASE branch, so a PR can never loosen its own gate) +
  `unknown→human` rule + Sigstore bundle (cosign; ed25519 local fallback offline).
  Shape follows SLSA provenance: in-toto Statement envelope (`subject` = diff digest,
  `predicateType` + `buildDefinition` with resolved digests), see slsa.dev/spec/v1.0/provenance.
- **Why rivals can't copy fast:** AI CodeOps packs are cloud-locked; AGT audit is generic with no
  per-PR schema; Sonar/Endor export mutable comments/labels. Ours is self-hosted, replayable,
  and schema-pinned so auditors/tools can validate without our infra.
- **Trigger:** `make verify` green on 20-trap replay. **Drop if:** OIDC/Rekor needs network on the
  demo floor or >1h to first signed bundle → local ed25519 only, note it in EVIDENCE.md.
- **Files:** `src/ledger/evidence.py` (`pack()`+`sign()`), `freezer/manifest.json` (manifest digest
  inside signed payload), `evidence/` dir.

### M3. Cold-start deterministic brief + policy simulator (3–4h, only if demo path is live)

- **What:** zero-history brief from `git diff merge-base..head` + import-graph (`blast.dependents`,
  `public_surface` per opendrs model): `Review first / Safe to skim` hunks, fixed check
  questions, top-5 architecture facts, `unknown→human` wherever the graph is blind.
  Plus `scripts/simulate.py --policy-threshold X`: replays golden corpus with a candidate
  cutoff and prints green/yellow/red counts + human-hours BEFORE merging a policy change.
  Precedent: melian-agent's triage-then-static-checks split (isolated base/head worktrees,
  introduced-results-only); Vigil's "static checks need no key or network — degraded, never useless."
- **Why rivals can't copy fast:** Sonar needs history/coverage/tags and can't gate PRs on Community;
  LLM gates need keys and are non-deterministic; Endor/Arcjet need agents/SDKs. Ours runs on a
  bare diff with zero setup.
- **Trigger:** main `/gate` demo path live. **Drop if:** behind at D3 — brief becomes a static
  markdown template, simulator cut entirely.
- **Files:** `src/gate/brief.py` (NEW, deterministic only), `scripts/simulate.py` (NEW),
  `docs/DEMO-SCRIPT.md` (cold-start 15s beat uses the brief).

## 7. Compliance gate (submission checklist — do before Dec 7 freeze)

Judges require "how AI is used"; licenses require attribution. Both are points, not risks.

**License table (verified 2026-12-03 via PyPI + repo LICENSE fetches):**

| Dependency | License | Evidence | Obligation for us |
|---|---|---|---|
| Own code (`src/`, `scripts/`, `ui/`) | MIT (our choice, see `LICENSE`) | — | Keep copyright header |
| `sie-sdk`, SIE server | Apache-2.0 | PyPI `sie-sdk v0.10.1` License field; `superlinked/sie` repo license; `docs/reference/contributing` | Apache-2.0 text + attribution in `THIRD-PARTY-NOTICES.md` |
| `detect-secrets`, `bandit`, `prometheus-client`, `cosign` | Apache-2.0 | PyPI + repo licenses (re-verify at build: `pip show <pkg>`) | Same as above |
| `GitPython` | BSD-3-Clause | `gitpython-developers/GitPython` setup.py classifiers (re-verify at build) | Keep copyright notice |
| `networkx`, `scikit-learn` | BSD-3-Clause | Upstream (re-verify at build) | Keep copyright notice |
| `FastAPI`, `PyYAML`, `pytest` | MIT | Upstream | Keep copyright notice |
| `uvicorn`, `httpx` | BSD-3-Clause | Upstream | Keep copyright notice |
| `gitleaks` binary | MIT (v8.30.1 feature-frozen; `gitleaks-action` needs free `GITLEAKS_LICENSE` key) | Repo + docs | No vendoring; call binary only |
| `trufflehog` | AGPL-3.0 since v3.0 — **DO NOT vendor, DO NOT offer scanning as a network service.** CI subprocess use only, unmodified. | Repo license | Never copy code into repo; never wrap as hosted API |
| SIE model weights (bge-m3, reranker, GLiNER, Qwen) | Vary per model | `superlinked.com/models` per-model page | We never distribute weights — API calls only. Re-check any model you self-host |

**Rules (binding, mirror in BUILD_RULES):**
1. No AGPL code in `src/` or published image layers. CLI-only tools stay outside the repo.
2. `THIRD-PARTY-NOTICES.md` lists every dependency above with license + URL. Update when `requirements.txt` changes (`make verify` fails if a pinned dep is missing).
3. Model weights are never committed. `sie-hf-cache/` is gitignored; `freezer/manifest.json` pins digests only.
4. `README.md` carries "How AI was used" (template below) — Geek Room requires this section.

**"How AI was used" (paste into README, fill brackets):**
> Built with AI pair-programming (code assistant + research agents) under human direction.
> Human decisions (defensible live): staged SIE policy plane per Superlinked #1044;
> SIE-senses/Python-decides split; fail-closed veto chain; cost-vs-random ledger;
> all thresholds calibrated on own-traffic, never copied. AI drafted code and ran
> literature sweeps; every architectural claim survived falsification review
> (see `contradictions-map.md`, hypotheses H1–H4) and is enforced by tests
> (`make verify` replays 20 traps + metering 20/20). [Team: 1 solo builder, Dec 5–11.]

**Done gate (submission day):**
- [ ] `LICENSE` (MIT) + `THIRD-PARTY-NOTICES.md` complete, every `requirements.txt` entry present
- [ ] No AGPL-vendored code: `grep -ri trufflehog src/ --include=*.py` shows only subprocess-call sites, zero copied logic
- [ ] README "How AI was used" filled, no brackets left
- [ ] `freezer/manifest.json` has no weight blobs (digests only)

Fallback: pre-recorded tab `replay from 2 min ago, same job_id` if live stalls. No raw secrets on screen (`[REDACTED]`).
