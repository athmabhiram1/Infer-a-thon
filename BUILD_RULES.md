# BatonGate — BUILD RULES (anti-hallucination contract, builder agent MUST obey)

This file overrides any guesswork. If PLAN.md / ARCHITECTURE.md / lane specs disagree, this file wins in this order: BUILD_RULES > ARCHITECTURE > PLAN > lane specs.

## 1. Context7 gate (MANDATORY before ANY code)

Before writing code that touches FastAPI or Docker, run Context7 and paste results into `docs/context7-log.md`:

- FastAPI: `resolve-library-id {query: "PR risk gate API with FastAPI", libraryName: "FastAPI"}` → use `/websites/fastapi_tiangolo` → `query-docs {libraryId, query: "POST gate endpoint with Pydantic validation and BackgroundTasks", language: "Python"}`
- Docker: `resolve-library-id {query: "Docker compose for local inference server", libraryName: "Docker"}` → use `/docker/compose` → `query-docs {libraryId, query: "healthcheck depends_on service_healthy named volume", language: "Python"}`
- Verified patterns to copy: FastAPI `BackgroundTasks` param (`background_tasks.add_task(fn, ...)` after response); Compose `healthcheck: test: [...]` + `depends_on: {dep: {condition: service_healthy}}` + top-level `volumes:`.

Do NOT invent FastAPI/Docker syntax from memory. If Context7 and memory disagree, Context7 wins.

## 2. SIE-first law (Track 2 filter — single-embed = fail)

Primary path MUST use SIE via `sie-sdk`. Direct HuggingFace (`FlagEmbedding`, `CrossEncoder`, `GLiNER.from_pretrained`, transformers CausalLM) is FORBIDDEN in prod path.

- Allowed: `pip install sie-sdk`; `from sie_sdk import SIEClient`; `from sie_sdk.types import Item`
- Allowed client: `SIEClient("http://localhost:8080")` (local) or `SIEClient()` with `SIE_API_KEY` (Serverless). `remote="forbid"` only at client level (`X-SIE-Remote: forbid`). No per-call remote.
- Allowed methods (verified 2026-12-03 against superlinked.com/docs/reference/sdk):
  `client.encode(model, Item|list)`,
  `client.score(model, query: Item, items: list[Item])` — Item objects, never raw strings,
  `client.extract(model, Item, labels|output_schema)` — NER/relations/zero-shot classification ONLY,
  `client.generate(model, prompt, *, max_new_tokens (required), temperature, ...)`,
  `client.chat_completions(model, [{"role":"user","content":...}], max_completion_tokens, temperature)` —
  REQUIRED form for `Qwen/Qwen3Guard-Gen-4B` (generative guard; user message ONLY, NO system/assistant messages),
  `client.wait_for_capacity(...)`.
- Typed predicate/choice/score questions (e.g. merge-ready? with probability) do NOT go through
  `extract` — route to `fastino/GLiNER2.5-Decide` via SIE OpenAI Decisions (`/v1/decisions`) / TypeSafe (`/v1/systemone`).
- FORBIDDEN methods (do not exist): `client.guard()`, `client.decide()`, `client.meter()`, `client.audit()`, SIE ledger/WORM API.
- `remote="forbid"` (`X-SIE-Remote: forbid`) applies ONLY to generation/extraction clients —
  embed/rerank/batch never relay, so never set forbid there (causes failures).
- `/v1/models/{id}/status` is NOT an SIE route (SIE has `/healthz /livez /readyz /v1/models /v1/models/:model`, WS `/ws/status`).
  Our `GET /v1/models/{id}/status` lives in OUR FastAPI wrapper (`src/api/main.py`), backed by `/ws/status` locally or a startup probe on Serverless.
- Server: `docker run -p 8080:8080 -v sie-hf-cache:/app/.cache/huggingface ghcr.io/superlinked/sie-server:latest-cpu-default` (CPU) or `:latest-cuda12-default` with `--gpus all`. The default CPU bundle EXCLUDES 4B+ generation/guard models and GLiNER2/privacy adapters (different bundles) and 7 pinned models exceed ~10.7B params — keep local CPU strictly for small encoders; call SIE Serverless (`https://api.superlinked.com`, $20 credits) for 4B+ generation/guard. Models load on FIRST request (cold 3-7 min). `503 PROVISIONING` + `Retry-After` normal — SDK `wait_for_capacity=True, provision_timeout_s=420` retries. NEVER `wait_for_capacity=False` on demo path.
- Direct HF allowed ONLY in `tests/` stand-ins and `selfcheck.py` (offline, no SIE). Prod `src/` must import `sie_sdk` only for inference. Lane 1 direct-HF snippets are test-only reference, not prod path. Code review rejects any `from FlagEmbedding|sentence_transformers|gliner` import in `src/`.

## 3. Pinned model IDs + thresholds (single source of truth)

`rules.yaml` owns these. Code loads via `yaml.safe_load`, never hardcodes. Catalog snapshots are dated: GET `/v1/models` returned 42 models on 2026-12-04 and 55 on 2026-12-05; re-verify if Serverless catalog changes:
- `BAAI/bge-m3` (embed, 1024-dim, max 8192; `:multivector`/`:sparse` variants available for hybrid retrieval)
- rerank default `Qwen/Qwen3-Reranker-4B` (Serverless-verified); cheap alt `Qwen/Qwen3-Reranker-0.6B` (Serverless-verified, $0.017/1M)
- `fastino/gliner2-large-v1` (extract NER, incl. PII label set; threshold 0.5; Serverless-verified)
- `knowledgator/gliclass-instruct-large-v1.0` (Serverless classify; ALWAYS chunk diffs client-side first — never rely on server-side truncation behavior you haven't tested live)
- `fastino/GLiNER2.5-Decide` (typed decisions via `/v1/decisions`, never `extract`)
- `superlinked/pii-redact` is NOT on Serverless: PII work goes through `gliner2-large-v1` with PII labels; never claim the dedicated endpoint
- `Qwen/Qwen3Guard-Gen-4B` via `chat_completions` user-msg-only + parse (never `pipeline("text-classification")`); malformed = BLOCK
- `Qwen/Qwen3.5-4B` (narration only, never verdict); remediation `Qwen/Qwen3.8-27B-FP8` (Serverless-verified; replaces absent GLM-5.3-Flash)
- Thresholds: `route_threshold 0.55, rerank_margin 0.15, gliner 0.5, guard per-policy (injection 0.72 / PII 0.55)`. Changing threshold = product change, version + eval re-run.

Bans: `bge-large-en-v1.5`, `ms-marco-*` as prod, `openai/privacy-filter`, `Qwen/Qwen3-4B` as guard, `gliner_small-v2.1`. Dim 1024 (not 768/384). Chunk diffs client-side before every extract call. QwenGuard is `chat_completions` user-msg-only + parse, never `pipeline("text-classification")`. Never compare guard/rerank scores 1:1 across different models without a same-eval ablation.

## 4. Fail-closed + evidence (SIE senses; Python decides; narrator explains)

- The SIE guard returns a constrained safety label; `src/guard/policy.py::evaluate(text, sie_results)` validates that signal, applies deterministic vetoes, and maps it to `{allow|redact|block, reasons, fail_closed, redacted_text}`. Only the separate narrator writes summary text; no model authors the gate verdict.
- BLOCK on: secret regex, injection regex, `>128KiB`, SIE error/empty/malformed, guard malformed, PII-redact error (regex fallback + degraded, never raw), budget over.
- Ledger: `ledger/audit.jsonl` append-only (`O_APPEND`, `chmod 444` per run), hash-chained `seq/prev_hash/entry_hash`. Metering from `result["request"]` only if present (`served_by/upstream/fallback_reason/usage/credits_debited`); absent = null, never fabricate. `served_by` = routing observability, not billing.
- Evidence: `evidence/evidence.json` schema (run_id, sie_server, models[], guards[], metering_sample, worm{path,entries,chain_valid,head_hash}, demo[], verdict PASS|FAIL). Validator requires all keys; PASS iff chain valid + demo actions match + warm_ms present.

## 5. File ownership (parallel writers must not share scopes)

- Lane 1: `configs/lane1_thresholds.yaml`, `src/gate/router.py`, `src/gate/freeze_leak.py`, `src/gate/schemas.py`, `src/gate/model_registry.py`, `tests/test_router.py`, `tests/test_freeze_leak.py`
- Lane 2 (M3/M4): `src/guard/policy.py`, `src/ledger/worm.py`, `src/ledger/evidence.py`, `src/api/main.py`, `ui/cockpit.html`, `Makefile`, `scripts/prewarm.py|demo.py|verify_chain.py|build_evidence.py`
- Lane 3: `demo/90sec.sh`, `EVIDENCE.md` (80 lines max), `docs/DEMO-SCRIPT.md`, `docs/RUBRIC-MAP.md`, `evals/golden/`, `freezer/manifest.json`
- Shared read-only: `rules.yaml`, `ARCHITECTURE.md`, `PLAN.md`. No lane edits another lane's files.

## 6. Done gates (verifier, not vibes)

- `make up` → first 200 OK <5min fresh clone. `loaded:true` before gate opens.
- `make verify` → freezer digest match + 20-trap replay green + `METERING EXACT: 20/20`.
- `make evidence` → timestamped bundle matching on-screen HUD.
- Demo: 1 GREEN + 1 RED + 1 YELLOW→GREEN agent fix + 1 SRE dry-run re-gate, URL bar visible, `[REDACTED]` never raw, fallback replay ready.
- Eval: 30–50 curated diffs (20-trap floor), win-rate vs flagship + cost-matched random + rework; precision@80%-recall; p95; ASR replay; $/fix. Never quote 85% standalone. Expand toward n=300 only if shortlisted for Dec 12 mentoring.
