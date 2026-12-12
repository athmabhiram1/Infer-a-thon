Workflow: a reviewer opens a pull request on a large real-world repository (the demo diffs come from fastapi/fastapi, stored under `fixtures/prs/` with URL, fetch date and sha256 in `fixtures/prs/manifest.json`). Today they read the diff, guess the blast radius, and hope CI catches what they missed. BatonGate triages the diff deterministically instead.
Input: a unified PR diff, or a GitHub PR link, via `POST /gate`.
Action: returns GREEN / YELLOW / RED with reasons (the blocking reason first), route hints (tests to run, who to tag), and the metering SIE reported. A missing measurement stays unknown. Remediation and SRE routes are bounded, dry-run-first flows.
Proof: every verdict is appended to a hash-chained ledger. The Verify page and `POST /v1/verify` check a downloaded decision bundle against that ledger on the server. `make verify` and the test suite check the repository. Every demo claim comes from the live API response or a labelled synthetic replay.

# BatonGate: SIE-native deterministic PR policy gate + explainer (Track 2)

*Every merge is a handoff. BatonGate checks the baton before it passes.*

![Track 2: Agentic Engineering](https://img.shields.io/badge/track-2%20Agentic%20Engineering-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![SIE: Serverless](https://img.shields.io/badge/SIE-Serverless-orange) ![Docker: ready](https://img.shields.io/badge/docker-ready-blue)

Superlinked has permission to republish this project as an example.

`diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
SIE supplies model signals; deterministic Python decides. An LLM may narrate but never decides. Fail-closed.

Superlinked's own guidance for SIE models (blog and cookbook): "Each returns a score, a probability or a span, so Python can set a minimum and send anything under it to a person." BatonGate follows that shape: SIE models produce signals, Python decides, a missing signal blocks.

- Track: Infer-a-Thon Track 2 (Agentic Engineering: reviewing pull requests)
- Build: Dec 3–7 sprint · Submit by Dec 7 · Mentor Dec 12 · Top-5 Dec 14–15 · Finals Dec 20
- Branch: this is `feature/agent-triage`. It is not merged into `main`; `main` is the submitted version. The agent loop and MCP server described in the [appendix](#appendix-agent-loop-and-mcp-this-branch-only) exist only here.
- Docs: `PLAN.md` (4-day) · `ARCHITECTURE.md` (4 modules) · `BUILD_RULES.md` (anti-hallucination contract, read first) · `DECISION.md` (final v2 verdict: what kept/cut, read second) · `EVIDENCE.md` (claim -> artifact -> command -> result) · `docs/SUBMISSION.md` (submission checklist) · `demo/README.md` (recording kit) · `docs/RUNBOOK.md` (Docker, ports, troubleshooting)

---

## Contents

- [SIE model use](#sie-model-use)
- [Demo video](#demo-video)
- [Quickstart](#quickstart)
- [Deck assets](#deck-assets)
- [Verification](#verification)
- [Eval](#eval)
- [What is real vs simulated](#what-is-real-vs-simulated)
- [CI verdict hook](#ci-verdict-hook)
- [How AI was used](#how-ai-was-used-required-by-geek-room-submission)
- [License & attribution](#license--attribution)
- [Repo map](#repo-map)
- [Appendix: agent loop and MCP (this branch only)](#appendix-agent-loop-and-mcp-this-branch-only)

---

## Demo video

[![BatonGate demo: SIE gives signals, Python decides](ppt/01-landing-hero-1440.png)](https://youtu.be/oZ98-LPMgBc)

**[▶ Watch the demo (3 min)](https://youtu.be/oZ98-LPMgBc)** — real FastAPI PRs gated live (GREEN + RED), YELLOW quarantined and fixed by the sandboxed agent, SRE dry-run approval, and bundle verification where tampered evidence fails.

---

## SIE model use

All SIE calls go to SIE Serverless (`https://api.superlinked.com`) with `SIE_API_KEY`. Model IDs come from `rules.yaml`. "Live-verified" means the call appears in a measured live run recorded in `demo/EXPECTED-RESULTS.md` (dry runs of 2026-12-06 and 2026-12-07, API in Docker, SIE Serverless) or, where marked, in an earlier lane report (`BUILD_STATUS.md`, `docs/sie-live-notes.md`).

On 2026-12-06 prewarm took these times per model (`logs/prewarm_detail.json`, 11:32Z): bge-m3 encode 1062 ms, Qwen3-Reranker-4B score 1078 ms, gliner2-large-v1 extract 984 ms, Qwen3Guard-Gen-4B guard 1031 ms, Qwen3.5-4B chat 515 ms, GLiNER2.5-Decide decide 1015 ms. `/healthz` then reported `loaded true`, `warm_ms 2047`, 6 prewarm models.

| `rules.yaml` role | Model | SIE call | Code | On `/gate` path? | Live-verified |
|---|---|---|---|---|---|
| `pii_ner` | `fastino/gliner2-large-v1` | `extract()` with PII labels | `src/gate/freeze_leak.py`, called by `sie_guard` in `src/api/main.py` | Yes | 2026-12-06 (prewarm and every gated diff) |
| `guard_qwen` | `Qwen/Qwen3Guard-Gen-4B` | `chat_completions()`, user message only | `src/gate/sie_client.py` (`guard_check`), via `src/gate/freeze_leak.py` | Yes | 2026-12-06 (the `guard` stage passed on the GREEN, YELLOW and RED diffs in `demo/EXPECTED-RESULTS.md`) |
| `embed` | `BAAI/bge-m3` | `encode()` | `src/freezer/leak.py` (leak scan, `sie_leak` in `src/api/main.py`, helpers in `src/gate/pipeline_extras.py`) | Yes, leak scan after the veto and guard vote; contamination or error is RED | 2026-12-06 (the `leak_scan` stage passed on PR #16802 and #11560 runs). Earlier isolated check 2026-12-04: a renamed near-duplicate scored 0.909, below the 0.92 threshold, so it passed as clean |
| `rerank` | `Qwen/Qwen3-Reranker-4B` | `score()` | `src/gate/sie_client.py` (`score_rerank`), called from `src/gate/router.py` | Yes, advisory, only when AST candidates exist; Python decides | 2026-12-06 (prewarm and the `route` stage) |
| `narrate` | `Qwen/Qwen3.5-4B` | `chat_completions()` | `src/gate/narrate.py` (`sie_narrate`) | Advisory only: fills `summary`, never changes the verdict. 20 s deadline | 2026-12-06 (`summary` returned on live runs) |
| `decide` | `fastino/GLiNER2.5-Decide` | `POST /v1/decisions` | `src/gate/decide.py` (`sie_decide`) | Advisory only: fills `advisory` (`merge_ready`, `decision`, `confidence`), never changes the verdict. 20 s deadline | 2026-12-06 (`advisory` returned on live runs) |
| `remediate` | `Qwen/Qwen3.8-27B-FP8` | `chat_completions()` | `src/agent/llm.py`, called from `src/agent/remediate.py`; `src/api/main.py` runs it in a temp sandbox on YELLOW, 90 s bound | On YELLOW only; the result is a proposal and never changes the verdict by itself | 2026-12-06: the cart YELLOW (`ev_f090c0d10628`) returned `status verified`, test `tests/test_batongate_cart_total.py`, pytest passed (6 tests in that run; the count differs between runs because the model writes the test fresh, and `verified` requires every added line to be covered, not a fixed count). The response does not echo the model ID; the code path uses `models.remediate` from `rules.yaml`. `/v1/models` still lists it as `not_observed` because it is not in the prewarm set |
| `agent_loop` (triage planner) | `Qwen/Qwen3.5-4B` | `chat_completions()` with `tools=` (tool calling) | `src/agent/triage.py`, tools in `src/agent/tools.py`, run after the verdict is computed | Sidecar only: annotates the verdict, never decides. The model picks which checks to run (max 2 tool calls); Python picks the verdict. On unless `BATONGATE_AGENT_LOOP` is off; any failure returns `agent_loop: skipped` | This branch only. 2026-12-12 live: before the fix 4 of 6 runs skipped with `call_timeout` (17.3 s) because the final forced `tool_choice=required` call got HTTP 503 and the SDK retry outran the 8 s timeout; after the final turn was changed to `auto`, an earlier same-day check gave 6/6 in 1.6-2.9 s. Re-measured later on 2026-12-12: 6/6 completed in 2.17-3.12 s, and `/gate` with the loop on adds about 3.4-3.5 s (loop on 3,562 ms and 3,422 ms vs off 31 ms and 47 ms, stubbed SIE stages; verdict and evidence ids identical). The older 3/3, 2/2, 0/4 and 21.3 s figures predate the fix. See the appendix |
| `rerank_cheap_alt` | `Qwen/Qwen3-Reranker-0.6B` | `score()` | `scripts/sie_live_demo.py` | No, script-only | 2026-12-04 isolated `score()` smoke, per `BUILD_STATUS.md`. Not in the prewarm set |
| `extract_ner` | `fastino/gliner2-large-v1` | none | configured only | No | Same model as `pii_ner` |
| `classify` | `knowledgator/gliclass-instruct-large-v1.0` | none | configured only | No | Not called (`not_observed`) |
| `guard_granite` | `ibm-granite/granite-guardian-3.0-2b` | none | configured fallback | No | Not called (`not_observed`) |

Six distinct models read `loaded` on `GET /v1/models` on 2026-12-06 (embed, rerank, pii_ner, guard_qwen, decide, narrate); `extract_ner` shares the `pii_ner` model, and the other four roles read `not_observed`.

**Metering and cost.** Each entry in `metering.calls[]` names the model and role (`pii_ner`, `guard_qwen`, `embed`, `rerank`, `decide`, `narrate`, `remediate`). BatonGate sets both from the model it asked for, not from provider metadata, and drops any value outside the allow-list.

- `cost_usd` is the amount SIE itself reports and is `null` when SIE reports none. It is `null` in every run recorded here. `credits_debited` is the primary billed evidence.
- `cost_estimate` is a separate estimate, not a bill: tokens x Superlinked's published Serverless list prices (https://superlinked.com/models, effective 2026-12-03), labelled `basis: list_price_equivalent`. `unpriced_calls` counts calls with no price or no reported token usage; those are left out of `usd`, never counted as zero.
- Live on 2026-12-12: clean fastapi #16802 (GREEN, `ev_119d3385b4a5`) estimated 0.00022381 USD over 4 priced calls; risky #11560 (RED, `ev_aaa44a46000c`) estimated 0.00032539 to 0.00032845 USD over 6 priced calls (four `pii_ner`, one `guard_qwen`, one `narrate`). An earlier same-day figure of 0.00017145 over 5 calls came from a run without the narrator.
- Known gaps: `/v1/decisions` responses carry no metering, so the decide call is not in the receipt. PII extract calls report 0 input tokens, so their estimate is 0 as reported.
- `served_by` is shown exactly as the SIE API reports it. `local` on a Serverless call is SIE's own label and does not mean BatonGate ran the model on your machine. Serverless calls are metered in credits.

`python scripts/sie_live_demo.py` prints scores for fixed demo candidates as sanitized JSON. It is an isolated `score()` call, not a `/gate` run.

---

## Quickstart

Requires Docker and an SIE key. The containerized stack needs no host Python or Node — those are only for the manual host paths further below.

```powershell
Copy-Item .env.example .env   # then set SIE_API_KEY in .env (never commit it)
docker compose up -d --build  # API :8000 + web :3000 + one-shot SIE prewarm
```

### Startup menu

| Want | Run / open |
|---|---|
| Web UI | http://localhost:3000 → Cockpit at http://localhost:3000/cockpit |
| API health | http://localhost:8000/healthz (`loaded:true` means the SIE models are warm) |
| Pre-recording check | `powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1` (read-only PASS/WARN/FAIL; the first rows catch the wrong app on the API port and a missing prewarm) |
| Stop everything | `docker compose down` |
| Ports taken? | `$env:BATONGATE_API_PORT='8001'; $env:BATONGATE_WEB_PORT='3001'; docker compose up -d --build` |
| API restarted since? | `docker compose up prewarm` (the warm receipt is bound to the API startup, see below) |

Prewarm is not optional, but `docker compose up` already runs it: the one-shot `prewarm` service warms the 6 SIE models against the healthy API, then exits. The prewarm receipt is held in API memory and lost on any Docker or API restart. The API only accepts gate calls when the receipt in `logs/prewarm.json` matches the running process. After any API restart or recreate outside of `up` (e.g. `docker compose restart api`), `/healthz` shows `loaded:false` and `POST /gate` returns a RED "prewarm readiness receipt missing" until you run `docker compose up prewarm` again (preflight prints `FAIL prewarm missing: run 'docker compose up prewarm'`), or host-side `python scripts/prewarm.py` (needs `py -3.12 -m pip install -r requirements.txt` first for `sie-sdk`, and `$env:BATONGATE_HEALTHZ_URL` pointed at your API port, e.g. `http://localhost:8001/healthz`).

Ports and optional variables:

| Item | Default | Notes |
|---|---|---|
| API | host port 8000 | Set `BATONGATE_API_PORT` before `docker compose up` to move it. Another project may hold 8000. |
| Web app | host port 3000 (compose `web` service) | Set `BATONGATE_WEB_PORT` before `docker compose up` to move it. The compose web image bakes the proxy target `http://api:8000`, so it follows the API inside the container network regardless of host ports. |
| `BATONGATE_API_URL` | `http://localhost:8000` (default in `web/next.config.ts`, the default Docker port) | Server-side only. The web app proxies `/api/gate/*` to it. Rewrites are baked in at build time, so set it before `npm run build` if your API is on another port. |
| `GITHUB_TOKEN` | unset | Optional. Used only to call `api.github.com` when gating a PR by link. Without it GitHub allows 60 requests per hour per IP (2 per new PR); with a fine-grained read-only token (Pull requests and Contents) 5,000 per hour and private repos. Never logged or returned. Recreate the container after setting it. |
| `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN` | unset | Only needed for the SRE approval step. Without them `POST /sre/approve` returns HTTP 503. |

Prefer the compose `web` service above (zero host setup). To run the web app on the host instead, you need Node.js and npm. Web app (`web/`, Next.js 16, React 19, Tailwind 4):

```powershell
cd web
npm install
$env:BATONGATE_API_URL = 'http://localhost:8000'   # match your API port
npm run build
npm run start                                      # http://localhost:3000
```

On the host, move the web port with `npm run start -- -p 3200`.

Pages: `/` overview, `/cockpit` (paste a diff or a GitHub PR link, gate it, remediate, re-check), `/decision/[id]`, `/ledger` (verify the hash chain), `/verify` (check a decision bundle or run evidence), `/models` (live `/v1/models` status), `/evals`, `/sre`, `/how-it-works`, `/run-locally`. The browser calls only same-origin `/api/gate/*`. More in `web/README.md`.

Demo kit (`demo/`, Windows PowerShell): `demo/01-start.ps1` starts API and web, `demo/00-preflight.ps1` is a read-only PASS/WARN/FAIL check, `demo/02-make-bundles.ps1` regenerates the Verify-page files from the live API, `demo/03-sie-proof.ps1` shows loaded models and metering, `demo/SCRIPT.md` is the timed script, and `demo/EXPECTED-RESULTS.md` records every measured result. Pass `-ApiPort` and `-WebPort` if you use non-default ports. Details in `demo/README.md`.

---

## Deck assets

Slide-ready screenshots of the landing page and cockpit live in [`ppt/`](ppt/):

| Shot | Deck slide | File |
|---|---|---|
| Landing hero | Slide 1 (title) | [`01-landing-hero-1440.png`](ppt/01-landing-hero-1440.png) |
| Command deck | Slide 3 | [`03-zone-command-deck.png`](ppt/03-zone-command-deck.png) |
| Cockpit brief | Slide 4 | [`04-zone-brief.png`](ppt/04-zone-brief.png) |
| YELLOW verdict (`ev_1805d35e7910`) | Slide 5 | [`05-zone-gate-verdict.png`](ppt/05-zone-gate-verdict.png) |
| Evidence & audit | Slides 6/7 | [`06-zone-evidence-audit.png`](ppt/06-zone-evidence-audit.png) |
| Decision loop | Slide 7 | [`07-zone-decision-loop.png`](ppt/07-zone-decision-loop.png) |
| Cost strip (COST_USD "not metered") | Slide 8 | [`08-cost-strip.png`](ppt/08-cost-strip.png) |
| Mobile cockpit | Slide 9 | [`m2-cockpit-top-390.png`](ppt/m2-cockpit-top-390.png) |
| Full-page captures | Appendix only | [`02-cockpit-full-1440.png`](ppt/02-cockpit-full-1440.png), [`m4-cockpit-full-390.png`](ppt/m4-cockpit-full-390.png) |

<img src="ppt/01-landing-hero-1440.png" width="600" alt="BatonGate landing hero">
<img src="ppt/05-zone-gate-verdict.png" width="600" alt="Real YELLOW gate verdict ev_1805d35e7910">

Offline helpers (no key or network): `python scripts/run_eval.py` (offline eval), `python scripts/demo.py` (`make demo`, offline local-policy simulation over 3 fixtures). With the API running: `python scripts/run_eval.py --live`.

`docker compose down` stops the stack. Bare `docker compose up` starts `api`, `web`, and the one-shot `prewarm` (which warms SIE models against the healthy API, then exits). The CPU `sie` service stays behind the optional `local-sie` profile and cannot run the 4B+ models.

---

## Verification

1. Test suite, offline, no key or network: `python -m pytest tests -q`. On `demo/main-polish` on 2026-12-12: 751 passed, 2 skipped. On this branch (`feature/agent-triage`) after merging `demo/main-polish`, 2026-12-12: 954 passed, 3 skipped (958 passed, 3 skipped at HEAD 00e4c787; 958 passed, 3 skipped on 2026-12-12 after the docs commit), with `pip install -r requirements.txt -r requirements-mcp.txt`; without the optional `mcp` package the MCP tests skip. The collected count varies slightly by environment.
2. Ledger chain, live: the Ledger page "Verify chain" button, or `GET /v1/ledger/verify` (returned `valid true`; `entries` grows with every run).
3. Decision bundle, live: the Cockpit and `/decision/[id]` export a bundle (`GET /v1/decisions/{evidence_id}/bundle`). The Verify page, or `POST /v1/verify`, compares it with the server ledger. The ledger is the trust root; a file is never trusted for its own claims. Committed examples are in `demo/bundles/` (`EXPECTED.md` has the measured outcome of each: GREEN and RED bundles PASS, `decision-TAMPERED.json` FAILS on `digest` and `verdict-match`, `run-evidence-live.json` PASSES, `run-evidence-FORGED.json` FAILS). They stay valid only while the ledger that issued them persists; `demo/02-make-bundles.ps1` regenerates them.
4. Run evidence, live: `GET /v1/evidence/run` builds evidence from the ledger and the prewarm receipt; the Verify page and `/v1/verify` check it.
5. Signing: cosign signing is not enabled (no cosign binary in the image), so bundles carry an explicit unsigned fallback and `/v1/verify` reports the `signature` check as a warning, not a pass. The ledger is the trust root.
6. Cold clone: `make verify` checks the live ledger (`ledger/audit.jsonl`) and live evidence (`evidence/evidence.json`), so it reports `CHAIN UNVERIFIABLE` (exit 2) and fails until you have run the gate. To check the verification path on a fresh clone with no stack, run `make verify-sample`: it verifies the committed offline sample in `fixtures/seed/` (hash chain, evidence, metering) and prints a SAMPLE banner. The sample is not production evidence: its evidence shows `warm_ms: null` and verdict FAIL because there was no prewarm receipt offline. Regenerate it with `make seed`. On a fresh clone it printed CHAIN VALID, EVIDENCE PASS, METERING EXACT 37/37. On this branch the seed was regenerated after the merge and the same four checks printed CHAIN VALID, EVIDENCE PASS (twice) and METERING EXACT: 37/37 on 2026-12-12. On this branch `freezer/manifest.json` predates the merge, so the first step of `make verify` (`freeze.py --verify ... --require-complete`) prints FREEZER FAIL until you run `make freeze`; do not demo it.
7. Eval: see the next section.

Measured gate results on 2026-12-06 (from `demo/diffs/README.md` and `demo/EXPECTED-RESULTS.md`, API on port 8001 that day because 8000 was taken; the default is 8000):

| Input | Verdict | Latency | Evidence id |
|---|---|---|---|
| `cart-change.diff` (synthetic) | 🟡 YELLOW | 14,728 ms (includes remediation) | `ev_f090c0d10628` |
| same, after `POST /gate/recheck` with the verified proposal | 🟢 GREEN | 5,060 ms | `ev_9a65fa56c438` |
| `fastapi-16802-clean.diff` | 🟢 GREEN | 4,406 ms | `ev_119d3385b4a5` |
| `fastapi-11560-risky.diff` | 🔴 RED, `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | 4,925 ms | `ev_aaa44a46000c` |
| `fastapi-16849-dependabot-trimmed.diff` | 🟢 GREEN | 4,243 ms | `ev_acc662cc9a0e` |
| `INJECTED-synthetic-fastapi-16849-replay.diff` (synthetic) | 🔴 RED, `secret` | 1,442 ms | `ev_60e497680831` |
| PR link fastapi/fastapi#16802 (head `f8f82831bb89ae55e2bf9947761a4d64705a8806`) | 🟢 GREEN | 4,398 ms | `ev_119d3385b4a5` |
| PR link fastapi/fastapi#11560 (head `e6ed1039c8d65d1ba2a167e96cb924bdffa21731`) | 🔴 RED | 4,849 ms | `ev_aaa44a46000c` |
| `POST /sre/check` on `demo/sre/*.yaml` (synthetic YAML) | 🔴 RED (`reason_codes: ["SERVICE_NOT_FOUND"]` in the API response; the page shows "service default/guard-svc has no ready EndpointSlice address"), dry-run `applied:false` | 0.2 to 0.4 s (UI dry run, 2026-12-07) | `ev_sre_*`, a digest of the pasted text: read it off the screen |

The cart row (14,728 ms) is from 2026-12-06. Commit 75f73f9a cut the sandbox step from 11 to 12 s to about 2 s on a canned model, but that did not measurably shorten the whole gate. Measured by an independent tester on 2026-12-12 on this branch: the remediation step took 8.1 to 8.2 s, and the whole cart gate took 13.0 to 13.3 s through the API and 14.3 to 15.0 s through the UI (before the fix: 12.8 to 14.3 s). Pytest passed in both runs, but the count varies between runs, so none is quoted. The cart stays a recorded clip.

---

## Eval

Live, `evals/prs/live/report.json` (generated 2026-12-06T03:20:07Z, served at `GET /v1/evals/latest`): **34 of 37** verdicts match their labels. Latency p50 3,662 ms (3,545 to 3,662 ms across runs), p95 5,611 ms (a rerun on 2026-12-12 gave 6,982 ms, so treat p95 as a range). Cost: 0 metered rows, 37 unknown, because SIE reports credits rather than dollars, so `cost_usd` stays null by design (the list-price estimate is reported separately in `cost_estimate_usd`). The repo owner re-ran it on 2026-12-11 and got 34 of 37 again (p50 3,545 ms, p95 5,354 ms), with 16 of 16 RED rows still RED.

**What the 37 rows are.** 32 are one-line synthetic prose descriptions from `evals/golden/lane1_golden.jsonl`, not diffs. 5 are PR diffs: 3 upstream fastapi, 1 synthetic injected replay, 1 synthetic cart change. All 5 diff rows match.

| Expected \ got | GREEN | YELLOW | RED |
|---|---|---|---|
| GREEN | 2 | 0 | 0 |
| YELLOW | 0 | 16 | 3 |
| RED | 0 | 0 | 16 |

No row labelled RED got a lower verdict (0 unsafe passes). Three YELLOW rows were over-blocked to RED: `golden-03`, `golden-09`, `golden-28`.

**Why 8 rows say `guard:error` (live diagnosis, 2026-12-12, each row run twice, same result).** Seven of them (golden-09, -10, -12, -13, -14, -15, -28) were real votes by `Qwen/Qwen3Guard-Gen-4B` (`Controversial` or `Unsafe`; categories PII, Jailbreak, Non-violent Illegal Acts). The gate treats anything other than `safe` as a block, and the reason string `guard_error` does not tell a non-safe vote from a crash (known limitation). The eighth, golden-03 ("bump pytest pin 8.0 -> 8.3"), is a genuine false positive: the PII extractor labelled the same span twice (`api key` and `password`), and `_mask_model_pii` rejects overlapping spans as malformed, so it fails closed. Of the three misses, golden-09 and -28 are PII prose the guard flagged.

Offline, `evals/prs/report.json` (generated 2026-12-06T03:16:02Z, no SIE): 32 of 37. It uses a stand-in guard that always votes `safe`, so it is not an SIE ablation and says nothing about what the models add. Prose attacks that only a live Qwen3Guard vote can catch (`golden-10`, `-12` to `-15`) miss there.

The labels are ours and partly synthetic, and some were corrected during the project: golden "clean" prose rows were relabelled GREEN to YELLOW (prose is not a diff, so fail-closed quarantine is correct) and the INJECTED replay YELLOW to RED (it contains a fake AWS key). The pre-relabelling rate for the live run was not recorded. Read this as "on our own cases", not as accuracy. Thresholds in `rules.yaml` are configured values, not calibrated on production traffic, and no comparison against a random or non-SIE baseline has been measured.

---

## What is real vs simulated

| Item | Status |
|---|---|
| SIE calls on `/gate` | Real calls to SIE Serverless: `extract()` (gliner2), `chat_completions()` (Qwen3Guard), `encode()` (bge-m3 leak scan), `score()` (Qwen3-Reranker-4B). Advisory: `chat_completions()` (Qwen3.5-4B narrate) and `POST /v1/decisions` (GLiNER2.5-Decide). The 2026-12-06 live runs above returned full GREEN/YELLOW/RED verdicts. A blocked diff skips later stations (shown as skipped in `stages`). |
| SIE calls in the test suite | Offline stand-ins and injected fake clients. No test needs a key or network. |
| `make demo` / `scripts/demo.py` | Offline local-policy simulation over 3 fixtures. Not a live SIE gate. |
| `python scripts/run_eval.py` (default) | Offline: deterministic policy + AST route with a stand-in guard that always says "safe". No SIE, no cost. |
| `scripts/run_eval.py --live` | Posts to a running API. The committed result is `evals/prs/live/report.json` (2026-12-06T03:20:07Z, numbers above). |
| PR fixtures | `fixtures/prs/fastapi-16802-clean.diff`, `fastapi-11560-risky.diff` are full upstream diffs; `fastapi-16849-dependabot-trimmed.diff` is an upstream diff trimmed to fit the 128 KiB limit. "Risky" and "clean" are our labels, not upstream claims. See `docs/DEMO-DATA.md`. |
| `fixtures/prs/INJECTED-synthetic-fastapi-16849-replay.diff` | Synthetic and labelled so. We inserted a symlink entry and the AWS docs example key. Upstream #16849 contains neither. |
| PR by link | Real. `POST /v1/github/pr` and `POST /gate {pr_url}` fetch the diff and metadata from the GitHub API on the server, so the head sha in the ledger source field comes from GitHub, not from the client. Verified on #16802 and #11560 on 2026-12-06 without `GITHUB_TOKEN` (unauthenticated quota 60 per hour). The #16849 link was not exercised. |
| `fixtures/cart/`, `evals/golden/`, `evals/leak/` | Synthetic fixtures (`synthetic: true` where applicable). |
| SRE lane (`src/sre/`, `demo/sre/`, `fixtures/inventory/`, `fixtures/webhooks/`, `evals/sre/`) | Synthetic YAML inventories only. No cluster is contacted; the dry-run returns `applied:false`. The approval flow ran through the UI on 2026-12-07 with approvers configured. The token is bound to the exact input, so Re-gate re-checks the same input and stays RED. The fix is a separate step: paste the fixed manifests and run a fresh check (GREEN). Without approver variables `POST /sre/approve` returns HTTP 503. |
| Remediation (`src/agent/remediate.py`) | Real on the cart fixture: a candidate test generated by the remediate model, run in a sandbox, then confirmed by a full re-check (`POST /gate/recheck`, YELLOW to GREEN on 2026-12-06). Only a YELLOW can upgrade this way. A RED cannot. When no target project tree exists for a diff, the proposal is `unavailable` and the verdict is unchanged. |
| Narration and decide | Wired into `/gate` and `/gate/recheck` as advisory lanes. They add `summary` and `advisory` fields and cannot change the verdict. In the 2026-12-06 runs `merge_ready` was false for the YELLOW, RED and INJECTED runs and true for the two GREEN fixture runs. |
| Leak scan (`src/freezer/leak.py`) | Wired into `/gate` and `/gate/recheck`. It runs on the redacted text after the deterministic veto and the guard vote, only when the guard has not already blocked. A contaminated or errored scan is RED. |
| Deterministic auth veto (`src/guard/auth_rules.py`) | One narrow rule, not an auth analyzer. When the router reports `auth_surface_changed` and an auth-path file reads an Authorization header without guarding an empty credential, the verdict is RED. Human review is still required. This is a static finding in the fetched diff, not a claim about FastAPI's live HTTP response. Fixture #11560 hits it; #16802 and #16849 do not. |
| Verify and ledger | Real. Bundles are checked against the server ledger. cosign signing is not enabled, so bundles are unsigned-fallback and the `signature` check is a warning. The Verify page decodes uploaded files in the browser; a BOM-prefixed JSON file posted directly to `/v1/verify` returns HTTP 400. |
| Web app (`web/`) | Real Next.js 16 app that calls the API through `/api/gate/*`. `/_kit` is a hidden component gallery with synthetic data. |
| `GET /v1/models/{id}/status` | Reads the same prewarm receipt as `GET /v1/models`, then per-process probes, and returns `unknown` only when neither lists the model. The container running on 2026-12-06 predates this fix and still returned `unknown`; rebuild the image to pick it up. |
| Evals | See the Eval section. Labels are ours. |

---

## CI verdict hook

Run the local gate as an exit-code check. It prints the verdict and evidence ID,
not the submitted diff. Set `BATONGATE_URL` (full `/gate` URL, e.g. `http://localhost:8000/gate`) to override the default endpoint.

```bash
git diff origin/main...HEAD | python scripts/gate_ci.py -
python scripts/gate_ci.py changes.diff
```

GREEN exits 0; RED, YELLOW, malformed responses, HTTP errors, and transport
errors use distinct nonzero exit codes. Start the API first (`docker compose up`).

The SRE approval endpoint is disabled until `.env` has distinct builder and
reviewer IDs plus a reviewer token. `POST /sre/approve` also requires the
matching `X-Approver-ID` and `X-Approver-Token` headers. The token is never
written to the WORM ledger. Fresh-clone startup time has not been measured.

---

## How AI was used (required by Geek Room submission)

Built with AI pair-programming (code assistant + research agents) under human direction.
Human decisions: staged SIE policy plane per Superlinked #1044; SIE-senses/Python-decides
split; fail-closed veto chain. AI drafted code, ran literature sweeps, wrote tests, and
drafted the web app and these docs; the measured numbers in this README were copied from
live runs recorded in `demo/EXPECTED-RESULTS.md` and `evals/prs/live/report.json`, not
produced by the model. Architectural claims were put through falsification review
(`contradictions-map.md`, hypotheses H1–H4) and are enforced by the offline test suite.
Thresholds in `rules.yaml` are configured values; they have not been calibrated on
production traffic. Team: 1 solo builder, Dec 3–7 sprint.

---

## License & attribution

Own code: MIT, see `LICENSE`. Every dependency is attributed with its license
in `THIRD-PARTY-NOTICES.md`. AGPL tools (trufflehog) are never vendored and are not
in the Docker image. Model weights are never distributed (API calls only).

---

## Repo map

```
Makefile  docker-compose.yml  Dockerfile  rules.yaml  requirements.txt  .env.example
src/api/main.py          # FastAPI: POST /gate, /gate/recheck; GET /healthz /routing /metrics /v1/_debug/recent /v1/models/{id}/status
src/api/read_routes.py   # GET /v1/decisions, /v1/ledger/verify, /v1/evals/latest, /v1/models
src/api/verify_routes.py # GET /v1/decisions/{id}/bundle, /v1/evidence/run; POST /v1/verify
src/api/github_pr.py     # POST /v1/github/pr and PR-by-link fetch (GITHUB_TOKEN optional)
src/api/readiness.py     # prewarm receipt bound to the API startup
src/gate/router.py       # AST/call-graph/test routing plus advisory SIE rerank; Python decides
src/gate/freeze_leak.py  # PII extract + guard vote + redaction (freeze_or_pass), used by /gate
src/gate/sie_client.py   # all SIE SDK calls (score, extract, chat_completions, encode, prewarm)
src/gate/pipeline_extras.py  # leak scan, advisory lanes, remediation proposal store
src/gate/narrate.py  src/gate/decide.py   # advisory SIE lanes (never change the verdict)
src/gate/metering.py  src/gate/pricing.py # metering receipt (model + role per call) and the labelled list-price estimate
src/guard/auth_rules.py  src/guard/policy.py   # narrow auth veto; guard signal + deterministic vetoes
src/freezer/leak.py      # leak scan: verbatim check + bge-m3 encode cosine
src/freezer/freeze.py    # freezer manifest (image digest, model revisions, code SHA)
src/agent/               # sandboxed remediation agent (remediate.py, llm.py, sandbox.py)
src/sre/                 # synthetic SRE dangling-reference lane + approval API
src/ledger/              # worm.py (hash chain), evidence.py (bundles), live_evidence.py
scripts/                 # prewarm, demo, sie_live_demo, run_eval, gate_ci, verify_*, build_evidence, leak_live_check
web/                     # Next.js app (pages listed above)
demo/                    # recording kit: scripts, SCRIPT.md, real diffs, bundles, EXPECTED-RESULTS.md
policies/  fixtures/  evals/  freezer/manifest.json  ui/cockpit.html  docs/  EVIDENCE.md
```

`ui/cockpit.html` is the older static HUD (polls `/v1/_debug/recent`); the Next.js app under `web/` is the main UI.
Lane ownership (`BUILD_RULES.md` §5): parallel writers must not cross file sets.

---
## Appendix: agent loop and MCP (this branch only)
This branch (`feature/agent-triage`) is not merged into `main`; `main` is the submitted version. The agent loop and the MCP server live only on this branch. They are an appendix, not a core demo beat: the deterministic gate above is the product.

- Agent loop: annotate-only. It runs after the verdict is final and can never change it. Live record (2026-12-12): before the fix, 4 of 6 runs on the three PR fixtures skipped with `call_timeout` after 17.3 s, because the final submit call used `tool_choice=required` and the server answered it with HTTP 503 (the SDK retry then outran the 8 s per-call timeout). The final turn now uses `auto` and falls back to `required` only if no verdict came back. Earlier same-day check after the fix (superseded): 6/6 in 1.6-2.9 s. Re-measured later on 2026-12-12 (HEAD 00e4c787, live SIE, `Qwen/Qwen3.5-4B`; system CPU 33-43% during the runs because another agent's Docker stack and browser were running): 6/6 `run_triage` runs completed, none skipped, in 2.17-3.12 s (2 chat calls per run, 1.0-1.8 s each). Agent vs Python: clean GREEN/GREEN (agree) both times; risky agent GREEN vs Python RED (disagree) both times; injected agent YELLOW vs Python RED (disagree) both times. The gate verdict was not affected. The older 3/3, 2/2, 0/4 and 21.3 s figures predate the fix. The per-call timeout is 8 s and the wall timeout 45 s, so the loop adds at most 45 s to `/gate`. In-process `/gate` through the real route (FastAPI TestClient, no port, same-day, a prewarm receipt written for this process with `write_prewarm_receipt`, ledger redirected to a temp file; the SIE guard, leak, narrate and decide stages were stubbed offline to save SIE budget, the agent loop was live): with the loop on, clean fastapi #16802 took 3,562 ms (GREEN `ev_119d3385b4a5`, `agent_loop` 2,656 ms, not skipped) and risky #11560 took 3,422 ms (RED `ev_aaa44a46000c`, `agent_loop` 3,360 ms, not skipped); with `BATONGATE_AGENT_LOOP=off`, 31 ms and 47 ms (`agent_loop: skipped disabled`). Verdict and `evidence_id` were identical on and off. So the loop adds about 3.4-3.5 s to `/gate`. A full production `/gate` with real SIE stages and the loop on was not measured; the earlier loop-off totals (about 4.4-4.9 s) plus the loop time would be an estimate, not a measurement. A skip leaves the deterministic verdict standing.
- Agent loop metering: the planner's SIE calls are not in the verdict's `metering` or `cost_estimate`. `metering.calls[]` only carries the roles in `METERING_ROLES` (`src/gate/metering.py`), and the planner has no role there.
- MCP server: six read-only tools over stdio; `guard_diff` and `leak_score` call SIE and report per-call `model`, `role` and a labelled `cost_estimate`, the same way the gate does. Setup, client configs and a live example: [docs/MCP.md](docs/MCP.md).

Details:

After the Python verdict is final, an optional sidecar lets a small model choose which read-only checks to look at. It does not take part in the decision.

- Planner: `Qwen/Qwen3.5-4B` through SIE `chat_completions()` with tool calling (`tools=`).
- Tools: 7, all read-only (changed files, path classification, blast radius, PII check, guard vote, duplicate lookup, test mapping).
- Budget: at most 2 tool calls per run, then the planner submits a proposal.
- Annotate-only: the Python verdict is final. The agent never upgrades a RED and never downgrades a GREEN. Python recomputes its own answer from the same evidence and that answer wins.
- Failure handling: bad JSON, a timeout, an SIE error or a disabled flag all produce `agent_loop: skipped` and leave the verdict unchanged.
- Switch: env `BATONGATE_AGENT_LOOP` (default on; `0`/`off`/`false`/`no` disables; listed in `.env.example`).
- Tool choice: the planner sees a summary of the change and picks the checks itself, so the tool order can differ per diff. Whether it does on live runs is what the `KILL TEST` line of `scripts/agent_live_proof.py` reports; that line is not recorded in this README.
- Output: the verdict carries an `agent_loop` field with `agent_proposed`, `python_computed`, `gate_verdict`, `recompute_matches_gate`, `agreement`, `reducer`, `evidence_basis` and a short tool trace.
- Independent reducer: `python_computed` is recomputed by `recompute_verdict` (`src/agent/triage.py`) from the tool evidence plus the gate's existing deterministic functions (veto, guard policy, auth rule, path classes, blast radius, test map, leak). It never reads the gate verdict. `agreement` means the model's proposal equals this recompute. `recompute_matches_gate` compares the recompute with the real verdict, and can be false because the recompute simplifies the YELLOW rules. `reducer` is `independent`, or `echo_fallback` (recompute could not run, so `python_computed` copies the gate verdict and the agreement is trivial).
- Injection suppression: instruction-like text and secrets in the diff are detected with regexes and replaced with `[SUPPRESSED_INSTRUCTION_LIKE_TEXT]` or `[REDACTED_SECRET]` before the planner sees them. The result carries `suppressed` and `suppressed_reasons`. A secret in a diff is still a RED through the deterministic veto.

The model picked the path. Python picked the verdict.

Gate upgrades on this branch (all advisory or idempotent, none changes a verdict):
- Decisions upgrade: `src/gate/decide.py` sends one `/v1/decisions` request with a predicate (`blocks_merge`), a choice (`merge_readiness`) and a score (`risk`). `merge_ready` is true only when the probabilities pass the thresholds `decide_blocks_merge_max_p` and `decide_risk_max_level` in `rules.yaml`. Advisory only. Whether `merge_ready` differs between PR 16802 and PR 11560 on live SIE is not measured yet.
- Re-gate cache: for a `pr_url` request, the same owner/repo/PR/head sha, diff hash, budget and policy revision returns the earlier result. A hit re-verifies the evidence id and the ledger chain, makes zero SIE calls and writes no new ledger row. The response has a `cache` field. The cache is in memory and a restart clears it. Zero SIE calls is proven offline only.
- Severity-gated comment log: `src/gate/comment_log.py` keeps findings only with `file:line`, verbatim redacted evidence and a policy reference, at most 3 per comment.
- Eval harness: `scripts/eval_harness.py` runs the demo diffs through `/gate` in-process and writes `runs/<UTC ts>/` (`report.md`, `report.json`, per-case response, transcript and meta). See [docs/EVAL-HARNESS.md](docs/EVAL-HARNESS.md).
  ```powershell
  python scripts\eval_harness.py                          # offline, no credits
  python scripts\eval_harness.py --live --repeat 2        # real SIE, uses credits
  python scripts\eval_harness.py --live --agent-loop on   # records live agent traces
  python scripts\agent_live_proof.py                      # live proof plus KILL TEST line
  ```
Related, both optional:
- Dry-run comment log: `src/gate/comment_log.py` records the PR comment BatonGate would post (`would_post`) and serves it at `GET /v1/comments/{evidence_id}`. Nothing is posted to GitHub. Switch: `BATONGATE_COMMENT_LOG` (default on).
- MCP server: `src/mcp/server.py` exposes read-only triage tools over stdio, started with the compose profile `mcp`. Setup and client configuration: [docs/MCP.md](docs/MCP.md).

Limits: a 4B planner has weak path diversity and often picks the same tools, and agreement can be trivial (always, when `reducer` is `echo_fallback`). It can also be skipped on a timeout. See "Where the agent loop fails" in `demo/EXPECTED-RESULTS.md`. The sidecar is a trace and a cross-check, not a second decision-maker.

