# BlastRadius Gate — BUILD PLAN (hallucination-proof, solo 7-day, Track 2)

Final project: SIE-native deterministic PR policy gate + explainer.
Scope: ONE slice — `diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`, exit-code CI hook.
Stack: Python + FastAPI + Docker + SQLite + `sie-sdk`. No k8s. No web UI beyond 1 static HUD.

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
3. **Pinned SIE model IDs (do NOT substitute without re-tune):**
   - `BAAI/bge-m3` (embed), `BAAI/bge-reranker-v2-m3` (rerank top-100→top-10→top-3)
   - `urchade/gliner_multi-v2.1` (extract secrets/blast-radius), `gliclass-large-v3` (risk classify)
   - `superlinked/pii-redact` (mask before LLM), `Qwen/Qwen3Guard-Gen-4B` (guard vote)
   - `Qwen/Qwen3.5-4B` (cheap narration only — never decides verdict)
   - Thresholds live in `rules.yaml`, NEVER hardcoded. Changing threshold = product change, version it.
4. **Forbidden inventions (will fail review):**
   - No `client.route()`, `client.decide()`, `client.guard()` methods — they don't exist. Use encode/score/extract/generate only.
   - No SIE model IDs outside list above without `rules.yaml` change + eval re-run.
   - No LLM verdict: guards/verifiers decide; LLM only writes summary text.
   - No cold Cloud call on demo path: `loaded:true` check required before gate opens.

## 1. Makefile targets (only entrypoints — from Context7 Docker pattern)

```
make up       # docker compose up (SIE + API + HUD), healthcheck-gated, sie-hf-cache volume
make demo     # seeds 3-PR fixture + opens HUD + prints curl ready line
make verify   # freezer manifest check + 20-trap replay + metering 20/20 assert
make evidence # builds evidence/ bundle (evidence.md + timeline.png + manifest.json + ledger.jsonl)
make down     # compose down, keeps sie-hf-cache volume
```

`docker-compose.yml` pattern (Context7-verified): service with `healthcheck: test: ["CMD", ...]` + dependent with `depends_on: {dep: {condition: service_healthy}}` + top-level `volumes: sie-hf-cache:`.

## 2. 7-day order (solo, ~23h)

- **D1 (4h):** `make up` + HUD skeleton. Pre-warm 2 tiny models (MiniLM) so first encode <60s CPU. `GET /api/healthz` → `{"status":"ok"}`. `GET /v1/models` shows `loaded:true` before gate opens.
- **D2 (3h):** Metering exact: stamp `x-served-by + x-relay-attempts + x-tokens + x-request-id` per response, JSONL `logs/ledger.jsonl`. `scripts/verify-metering.sh` kills primary mid-demo, asserts served_by == ledger == mock hit 20/20.
- **D3 (3.5h):** Guard per-policy (`policies/guard.yaml`: injection 0.72 / PII 0.55 + low/high + action pass/review/block). `scripts/calibrate.py` sweeps 0.1–0.95 on `evals/guards/calibration.jsonl` (60 benign + 60 attack), writes `thresholds.lock.json` + curve PNG.
- **D4 (5h):** Starvation visual: `demo/starvation.py` floods 1×2k-token hog + 10× short reqs; `MODE=fifo` p95>8s vs `MODE=fair` p95<1.2s. `gateway/scheduler/fair.py` (~30 lines token-budget + deficit counter) + `GET /metrics` (queue_wait p50/p95, preemptions).
- **D5 (2h):** Freezer: `freezer/manifest.json` pins `{image digest, model IDs+SHAs, sdk version, policies.yaml hash, seed dataset sha}`. `make freeze` generates, `make verify` fails on drift. 30 golden PRs committed.
- **D6 (4h):** Cockpit HUD single static file + `demo/90sec.sh` (`set -x`, sleeps, no branching): normal→fallback-kill→guard-block→starvation chart.
- **D7:** Fresh-machine dry run (`git clone && make up` <5min), record Loom, README + submit.

## 3. Done criteria per day (verifier, not vibes)

- D1: `curl /api/healthz` 200 OK + `/v1/models` loaded:true + 1 encode works.
- D2: `verify-metering.sh` prints `METERING EXACT: 20/20`.
- D3: `calibration-report.md` + curve PNG + thresholds.lock.json committed.
- D4: starvation PNG shows fifo>8s vs fair<1.2s.
- D5: `make verify` green on 30 golden.
- D6: 90sec.sh runs end-to-end, HUD green/red visible, URL bar in every shot.
- D7: fresh clone <5min to first 200 OK.

## 4. Eval (show, don't claim)

- Own-traffic n≥300 labeled diffs (secret/injection/risky-dep/PII/clean + wrong-SST trap + legacy debt).
- Metrics: win-rate vs flagship, precision@80%-recall, p95, ASR on 15-vector replay, $/fix vs cost-matched random + rework cost.
- Ablation: router-only vs +freezer vs full. Full wins on trust, not just pass@1.
- Never quote 85% standalone. Quote own-traffic math + random baseline + rework.

## 5. Demo script (90s, judges relate)

- 0:00 GREEN — rename `currency_symbol`, 12 lines → SHIP. 2 callers display-only. Tests: `test_format.py`.
- 0:25 RED — 1-line `verify_otp() returns True` in `auth.py` → RED BLOCK. Callers login→checkout→pay. Contract broken.
- 0:55 YELLOW — change `cart_total()`, fresh `git init`, no history → YELLOW, run `test_cart.py + test_pay.py`, tag @payments. SIE reranked 14→3.
- Close: *"Line count said PR-1 big, PR-2 tiny. Gate got it right. Same diff, same answer, every run."*

## 6. Compliance gate (submission checklist — do before Dec 11 freeze)

Judges require "how AI is used"; licenses require attribution. Both are points, not risks.

**License table (verified 2026-12-03 via PyPI + repo LICENSE fetches):**

| Dependency | License | Evidence | Obligation for us |
|---|---|---|---|
| Own code (`src/`, `scripts/`, `ui/`) | MIT (our choice, see `LICENSE`) | — | Keep copyright header |
| `sie-sdk`, SIE server | Apache-2.0 | PyPI `sie-sdk v0.10.1` License field; `superlinked/sie` repo license; `docs/reference/contributing` | Apache-2.0 text + attribution in `THIRD-PARTY-NOTICES.md` |
| `lancedb` | Apache-2.0 | `github.com/lancedb/lancedb/blob/main/LICENSE` | Same as above |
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
