# BlastRadius Gate — BUILD RULES (anti-hallucination contract, builder agent MUST obey)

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
- Allowed methods only: `encode(model, Item|list)`, `score(model, query, items)`, `extract(model, Item, labels)`, `generate(...)`, `chat_completions(...)`, `wait_for_capacity(...)`.
- FORBIDDEN methods (do not exist): `client.guard()`, `client.decide()`, `client.meter()`, `client.audit()`, SIE ledger/WORM API.
- Server: `docker run -p 8080:8080 -v sie-hf-cache:/app/.cache/huggingface ghcr.io/superlinked/sie-server:latest-cpu-default` (CPU) or `:latest-cuda12-default` with `--gpus all`. Models load on FIRST request. `503 PROVISIONING` + `Retry-After` normal — SDK `wait_for_capacity=True, provision_timeout_s=420` retries. NEVER `wait_for_capacity=False` on demo path.
- Direct HF allowed ONLY in `tests/` stand-ins and `selfcheck.py` (offline, no SIE). Prod `src/` must import `sie_sdk` only for inference. Lane 1 direct-HF snippets are test-only reference, not prod path. Code review rejects any `from FlagEmbedding|sentence_transformers|gliner` import in `src/`.

## 3. Pinned model IDs + thresholds (single source of truth)

`rules.yaml` / `configs/lane1_thresholds.yaml` owns these. Code loads via `yaml.safe_load`, never hardcodes:
- `BAAI/bge-m3` (embed, 1024-dim, max 8192), `BAAI/bge-reranker-v2-m3` (rerank, trunc 512)
- `urchade/gliner_multi-v2.1` (extract, `urchade/` prefix mandatory, threshold 0.5)
- `superlinked/pii-redact` (mask, span count logged), `Qwen/Qwen3Guard-Gen-4B` (guard, generative parse `Safety:`, malformed=BLOCK)
- `Qwen/Qwen3.5-4B` (narration only, never verdict)
- Thresholds: `route_threshold 0.55, rerank_margin 0.15, gliner 0.5, guard per-policy (injection 0.72 / PII 0.55)`. Changing threshold = product change, version + eval re-run.

Bans: `bge-large-en-v1.5`, `ms-marco-*` as prod, `openai/privacy-filter`, `Qwen/Qwen3-4B` as guard, `gliner_small-v2.1`. Dim 1024 (not 768/384). Reranker trunc 512 (not 8192). QwenGuard is `CausalLM.generate` + parse, not `pipeline("text-classification")`.

## 4. Fail-closed + evidence (deterministic decides, LLM explains)

- Guard policy in `src/guard/policy.py::evaluate(text, sie_results)` returns `{allow|redact|block, reasons, fail_closed, redacted_text}`. No LLM grading.
- BLOCK on: secret regex, injection regex, `>128KiB`, SIE error/empty/malformed, guard malformed, PII-redact error (regex fallback + degraded, never raw), budget over.
- Ledger: `ledger/audit.jsonl` append-only (`O_APPEND`, `chmod 444` per run), hash-chained `seq/prev_hash/entry_hash`. Metering from `result["request"]` only if present (`served_by/upstream/fallback_reason/usage/credits_debited`); absent = null, never fabricate. `served_by` = routing observability, not billing.
- Evidence: `evidence/evidence.json` schema (run_id, sie_server, models[], guards[], metering_sample, worm{path,entries,chain_valid,head_hash}, demo[], verdict PASS|FAIL). Validator requires all keys; PASS iff chain valid + demo actions match + warm_ms present.

## 5. File ownership (parallel writers must not share scopes)

- Lane 1: `configs/lane1_thresholds.yaml`, `src/gate/router.py`, `src/gate/freeze_leak.py`, `src/gate/schemas.py`, `src/gate/model_registry.py`, `tests/test_router.py`, `tests/test_freeze_leak.py`
- Lane 2 (M3/M4): `src/guard/policy.py`, `src/ledger/worm.py`, `src/ledger/evidence.py`, `src/api/main.py`, `ui/cockpit.html`, `Makefile`, `scripts/prewarm.py|demo.py|verify_chain.py|build_evidence.py`
- Lane 3: `demo/90sec.sh`, `demo/starvation.py`, `EVIDENCE.md` (80 lines max), `docs/RUBRIC-MAP.md`, `evals/golden/`, `freezer/manifest.json`
- Shared read-only: `rules.yaml`, `ARCHITECTURE.md`, `PLAN.md`. No lane edits another lane's files.

## 6. Done gates (verifier, not vibes)

- `make up` → first 200 OK <5min fresh clone. `loaded:true` before gate opens.
- `make verify` → freezer digest match + 20-trap replay green + `METERING EXACT: 20/20`.
- `make evidence` → timestamped bundle matching on-screen HUD.
- Demo: 1 GREEN + 1 RED + 1 YELLOW cold-start, URL bar visible, `[REDACTED]` never raw, fallback replay ready.
- Eval: n≥300 own-traffic, win-rate vs flagship + cost-matched random + rework; precision@80%-recall; p95; ASR replay; $/fix. Never quote 85% standalone.
