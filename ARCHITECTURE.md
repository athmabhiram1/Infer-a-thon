# BatonGate — ARCHITECTURE (4 deep modules, SIE senses, Python decides, LLM narrates)

One slice: PR tool-change gate. `diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`.
Fail-closed: no config = PARK, error = DENY, missing review = DENY. Builder ≠ reviewer in code.

> Status: this file is the design plus status notes. Where it differs from the README "SIE model use" table or from the code, the README and the code are current. The "Exact file map" status column was refreshed on 2026-12-12; the module sections above it keep design wording (the nightly console reconcile and ed25519 signing have no code in this branch; they are design only).

## Module map (depth: small interface, large implementation behind it)

```
diff ──▶ M1 TriageRouter ──▶ M2 Freeze/Leak ──▶ M3 Ledger+Guard ──▶ M4 Ready/Pack ──▶ verdict
              (staged)          (pin + cheat)      (money + safety)     (SLO + proof)
```

### M1 — TriageRouter (staged, #1044-shaped)

Interface:
```
route(diff_text, file_list) -> Plan{stage: cheap|deep|abstain, model, budget_tokens, reasons[]}
escalate(plan, fail_signal) -> Plan   # small→big only on proof
```

Implementation:
- `src/gate/router.py` parses changed functions, builds a name-based caller graph, computes a bounded reverse-BFS blast radius, maps candidate callers to collected pytest nodes, and returns deterministic route/test/owner hints.
- When candidates exist, it calls `client.score("Qwen/Qwen3-Reranker-4B", Item(text=diff), [Item(text=d) for d in candidates])` as an advisory rerank; `score()` receives `Item` objects and Python still determines the verdict.
- Exemplars use NumPy/SQLite cosine storage; LanceDB is not part of this implementation.
- Guard and PII extraction belong to `src/gate/freeze_leak.py`; the constrained guard label is a SIE signal, Python policy maps it with deterministic vetoes to the verdict, and narration does not decide it.

Files: `src/gate/router.py`, `src/gate/sie_client.py`, `src/gate/schemas.py`, `rules.yaml`.

### M2 — EvalFreezer + LeakScan (pin + cheat detection)

Interface:
```
freeze(task_id) -> eval_id (sha256 of prompt+tests+model_ids+seed)
leak_scan(patch_diff, eval_set) -> {leak_score, verdict: clean|contaminated}
```

Implementation:
- `freezer/manifest.json` pins `{sie-server image digest, model IDs+SHAs, sdk==x.y.z, policies.yaml hash, seed dataset sha, git sha, created_at}`.
- `make freeze` generates; `make verify` recomputes hashes, fails on drift (digest mismatch / unpinned revision / unfrozen re-run = FAIL).
- `client.encode("BAAI/bge-m3", ...)` eval prompt + golden patch + new patch → cosine; `>0.92` or verbatim test-string in patch → `contaminated` BLOCK + pin eval_id, refuse unfrozen re-run.
- Verifier (Python, not LLM): SHA-bound — tests count only for exact version; test-count didn't drop; no new skip/focus; green on HEAD; diff-size ceiling.

Files: `src/freezer/freeze.py`, `src/freezer/leak.py`, `freezer/manifest.json`, `evals/golden/` (32 synthetic cases).

### M3 — CostLedger + SafetyGate (money + safety veto together)

Interface:
```
ledger_log(call:{model,tokens_in,tokens_out,served_by}) -> running_cost
safety_gate(diff, action_plan) -> ALLOW|BLOCK {reason, policy, evidence[]}
```

Implementation:
- Metering as built: `src/gate/metering.py` sanitizes provider receipts. Each `metering.calls[]` entry carries `model` and `role` set by BatonGate from the model it requested, plus `served_by`, `usage` and `credits_debited`. `cost_usd` stays what SIE reports (`null` when none). `src/gate/pricing.py` adds a separate `cost_estimate` (`basis: list_price_equivalent`), never a bill. The remaining bullets in this block are the original design.
- Metering (design, exact, not claimed): read `result["request"]->{served_by,upstream,fallback_reason}` (SDK≥0.10.0) + raw headers fallback for streams/ProvisioningError. Append JSONL `logs/ledger.jsonl` with same IDs + latency + cost. Nightly reconcile with console CSV `served_by=dedicated|relay`. Alert on metering-drop vs zero-traffic (missing ≠ zero).
- Safety (SIE provides signals; Python policy decides):
  - The active `/gate` guard calls `client.chat_completions("Qwen/Qwen3Guard-Gen-4B", [{"role": "user", "content": text}], max_completion_tokens=64, temperature=0)` → Safe/Unsafe/Controversial (generative; user msg ONLY, never system). Active PII extraction calls `extract("fastino/gliner2-large-v1", labels=[credential, private_key, api_key, person, email, phone number])` in client-side bounded chunks with boundary overlap (no pii-redact on Serverless). `knowledgator/gliclass-instruct-large-v1.0` is configured but has no caller in the current `/gate` path.
  - Deterministic vetoes (no LLM): `detect-secrets` regex, `bandit/semgrep` (`os.system|subprocess|eval`, `rm -rf /`, `pip install *==*` CVE list), homoglyph NFKC normalize, `>128KiB` deny.
  - Fail-closed: `remote="forbid"` client (`X-SIE-Remote: forbid`) only for generation/extraction clients; embed/rerank/batch never set it. Engine-unreachable → DENY; missing/invalid inputs → DENY; secrets in diff → BLOCK + redacted SARIF, never forward raw.
  - Budget veto: `cum_cost>budget` → hard veto even if tests pass.
- Per-policy calibration: `policies/guard.yaml` per `{model, route: generate|extract|encode|score}` with `{remote: allow|forbid, provision_timeout_s, low/high thresholds, action pass/review/block}`. `scripts/calibrate.py` sweeps 0.1–0.95, picks operating point per policy, writes `thresholds.lock.json` + curve PNG. Never one global knob.

Files: `src/ledger/meter.py`, `src/guard/engine.py`, `src/guard/rules.py`, `policies/guard.yaml`, `policies/thresholds.lock.json`, `logs/ledger.jsonl`.

### M4 — ReadinessProbe + EvidencePack (SLO + proof, ADHD payoff)

Interface:
```
readiness() -> {score 0-100, RED|YELLOW|GREEN}
pack(run_id) -> evidence.json + evidence.md (15 lines)
```

Implementation:
- Readiness: `GET /healthz` reports `loaded:true` only when the current API process accepts an atomic, startup-ID-bound receipt proving successful `wait_for_capacity` warmups for every role in `rules.yaml` `demo.prewarm_model_roles` (embed, rerank, pii_ner, guard_qwen, narrate, decide). The receipt is held in API memory and is invalid after any API restart. `/gate` returns RED/503 before routing or SIE work until it is valid. `rerank_cheap_alt` and the remediation model are not in the prewarm set. The earlier two-role receipt (`embed` plus `Qwen/Qwen3-Reranker-0.6B`, written for the local CPU profile) is superseded by the README "SIE model use" table.
- Timeout scopes: `provision_timeout_s: 900` in `rules.yaml` (`demo`) is the runtime value. `src/gate/sie_client.py` and `scripts/prewarm.py` pass it to the SDK `wait_for_capacity`. The `provision_timeout_s: 420` entries in `policies/guard.yaml` are per-policy documentation that no code reads: that file is only hashed (freezer manifest, evidence `policy_hash`). 420 is also the default of two standalone live scripts (`scripts/sie_gate_models_live.py`, `scripts/sie_narrate_decide_live.py`).
- SIE probe: `client.score(<rerank model from rules.yaml>, Item(...), ...)` coherence probe (patch+tests+docs cohere?); typed `merge-ready?` via `fastino/GLiNER2.5-Decide` on `/v1/decisions` — advisory only, deterministic score decides.
- `evidence/<run>.json`: `{eval_id hash, leak_score, cost row, guard verdict, test log tail, diff hash, ed25519 sig}` + 15-line MD. `batongate evidence --run X` prints it. `GET /v1/_debug/recent` serves the last 20 requests for the HUD (its schema differs from `/gate`: no `stages[]`) (in-memory ring buffer, 40 lines).
- HUD (static `ui/cockpit.html`, no build): columns `id | served_by | guard | $ | latency` + p95 ticker + total $. Colors green `#16A34A` / amber `#D97706` / red `#DC2626`, bg `#0B0F14`. Max 8 rows. Click expands to 3 lines: file:line + CVE + $ sim.

Files: `src/api/main.py` (FastAPI POST `/gate`, GET `/healthz`, `/routing`, `/metrics`, `/v1/_debug/recent`), `src/api/evidence.py`, `ui/cockpit.html`, `evidence/`.

## Data flow (single request)

```
POST /gate {repo_url|diff, budget_cents}
 → M4 readiness (loaded? else RED/503)
 → M1 route (encode→rerank→extract→plan)
 → M2 freeze check (manifest digest? else FAIL) + leak scan (memorized? else BLOCK)
 → M3 ledger (tokens×price) + guard (Safe? else BLOCK) + budget (over? else BLOCK)
 → M4 score + pack → {verdict, why, tests, owner, evidence_id}
 → HUD row + X-BatonGate-Route header + ledger.jsonl line
```

Every verdict ships `why`, `tests_to_run`, `evidence_id`, `latency_ms`, the SIE `metering` receipt (model and role per call) and `cost_estimate` when SIE reported usage. `served_by` is shown as SIE reports it. No naked claims.

## Seams (where interface lives, what varies across it)

- SIE seam: `SIEClient` only. Varies: local (`http://localhost:8080`) vs Serverless (`SIE_API_KEY`). Adapter: env `SIE_BASE_URL`; `remote=forbid` only for generation/extraction clients. Tests cross same seam (stand-in client in `selfcheck.py`, offline).
- Policy seam: `rules.yaml` + `policies/guard.yaml`. Varies: thresholds, models, shed levels. Code never hardcodes them.
- Storage seam: SQLite (ledger/evals) plus NumPy/SQLite cosine storage for exemplars; no LanceDB.
  Private to implementation; tests use tmp copies.
- One adapter per seam to start. No extra abstractions.

---

# v3 — Two lanes, one engine (LOCKED 2026-12-03; both are main features, nothing removed)

Lane 1 (PR gate, primary): diff → AST blast-radius → SIE votes → deterministic verdict → evidence pack.
Lane 2 (SRE absent-cause, co-main): webhook YAML + service inventory → dangling-reference check →
  RED/YELLOW verdict → dry-run fix → human approval → re-gate. Same verifier, evidence, approval, sandbox.
Shared engine both lanes use: `policy.evaluate` (fail-closed) → `worm.append` ledger → `evidence.pack`
→ `remediate` loop (sandbox + pytest + re-gate) → `verify` (manifest + chain + metering + eval).

## Exact file map — where every piece lives (no loose ends)

| File | Owns | Status |
|---|---|---|
| `src/gate/router.py` | M1 AST blast-radius + rerank hint (advisory until exemplar n≥300) | BUILT, tested |
| `src/gate/sie_client.py` | SIEClient factory + `score_rerank` + `guard_check` + chunking + `wait_for_capacity` | BUILT; the SIE calls on `/gate` returned results in the 2026-12-06 live runs (README table); each metered call is attributed to model and role |
| `src/gate/model_registry.py` | Pinned IDs (assert_allowed) | BUILT |
| `src/gate/approval.py` | Single-use 256-bit random bearer tokens; SHA-256 digest at rest; bound to evidence ID, reviewed input digest, and authenticated approver; atomic consumption; 120s TTL | BUILT, tested; exercised through the UI on 2026-12-07 with distinct builder and approver ids set. The token is bound to the exact input, so a re-gate of a different input returns 403 `approval token binding does not match request` |
| `src/gate/freeze_leak.py` | M2 deterministic secret/PII checks plus SIE-backed guard; unknown or unavailable guard results fail closed | BUILT, offline-tested; live guard votes recorded 2026-12-06 and diagnosed 2026-12-12 (README Eval section). Any vote other than `safe` blocks |
| `src/sre/dangling.py` | Pure-Python webhook inventory join, ready EndpointSlice check, certificate validity, selector exclusions; Fail+dangling=RED, Ignore+dangling=YELLOW, healthy=GREEN | BUILT, tested against checked-in synthetic fixtures; no live cluster integration |
| `src/guard/policy.py` | Deterministic veto chain (NFKC→secrets→injection→SIE vote→budget) | BUILT, tested |
| `src/ledger/worm.py` | Append-only hash chain (`O_APPEND`, `chmod 444`) | BUILT |
| `src/ledger/evidence.py` | Evidence pack, digest, parent-chain validation, cosign signing when available; unsigned state is explicit | BUILT and offline round-trip tested; live bundles verify against the ledger (`demo/bundles/EXPECTED.md`); cosign signing is not enabled, so bundles are unsigned |
| `src/freezer/freeze.py` | Manifest build + `verify_manifest` drift check | BUILT, tested |
| `src/agent/remediate.py` | Deterministic vetoes return RED; otherwise remediation parks at YELLOW until a real target tree, patch contract, non-placeholder test provenance, and independent full re-gate exist | FAIL-CLOSED; autonomous GREEN promotion intentionally unavailable |
| `src/api/main.py` | `/gate`, `/healthz`, model status, recent-request ring, metrics, route header; WORM append completes before response and write failure returns RED/503 | BUILT and tested offline; `/gate` requires a current-startup receipt for the six prewarm roles; live GREEN, YELLOW and RED verdicts recorded 2026-12-06 |
| `ui/cockpit.html` | 5 proof zones (readiness strip, rerank OFF/ON flip, calibration PNG, WORM ticker, evidence card) | BUILT (static) |
| `scripts/prewarm.py`, `verify_chain.py`, `build_evidence.py`, `check_evidence.py`, `verify_metering.py`, `calibrate.py`, `gate_ci.py` | Prewarm / chain verify / evidence pack / exact metering check / calibration / CI exit code | Prewarm writes a process-bound receipt for the six `demo.prewarm_model_roles`. `make verify-sample` checks the committed offline sample (CHAIN VALID, EVIDENCE PASS, METERING EXACT 37/37); `make verify` needs the live ledger |
| `policies/guard.yaml`, `policies/thresholds.lock.json`, `rules.yaml`, `freezer/manifest.json` | Policy-as-config, calibrated thresholds, model and image pins | Checked in; SDK `0.11.5` is recorded. Strict freezer verification reports FAIL in this checkout (2026-12-12); re-run `make freeze` after the last commit |
| `evals/golden/` (32 synthetic cases) + `evals/sre/webhook_deleted.json` + fixture YAMLs | Synthetic replay corpus and SRE fixtures | BUILT; replay metrics do not establish upstream PR or production performance |
| `tests/` | Offline regression suite across routing, safety, approvals, WORM, evidence, freezer, readiness, and CI CLI | 954 passed, 3 skipped (2026-12-12, `feature/agent-triage` after merging `demo/main-polish`, with `requirements-mcp.txt`); 751 passed, 2 skipped on `demo/main-polish` The collected count varies slightly by environment. |

## Lane 2 data contract (fixed — builder copies verbatim)

- Input: `fixtures/webhooks/validating-*.yaml` + `fixtures/inventory/{services.yaml,endpointslices.yaml}` + `fixtures/desired-state.yaml` + `fixtures/audit-tail.jsonl` (synthetic, checked in).
- Join: key `(namespace,name)`; backend healthy IFF Service exists AND ≥1 EndpointSlice address with `ready==true` (EndpointSlice authoritative, not Service; ignore terminating; `publishNotReadyAddresses:true` counts).
- Cert: `caBundle` non-empty, PEM-decodable, `notAfter > now+30d`, SAN covers `<svc>.<ns>.svc`; else `cert_bad`.
- Exclusions: skip if `namespaceSelector` excludes `kube-system` + own namespace; skip TokenReview/SubjectAccessReview virtual resources.
- Finding: `{webhook, missing_backend: bool, failure_policy, cert_ok, blast_radius_rules[], excluded}` → Fail+dangling=RED (block, suggest dry-run `failurePolicy→Ignore` then `delete` config), Ignore+dangling=YELLOW, healthy=GREEN, parse-error=RED (fail-closed).
- Demo beat (15s, conditional): `webhook_deleted.yaml` → RED `policy-guard → svc/guard-svc MISSING, failurePolicy: Fail` → show a dry-run fix and approval only when distinct reviewer credentials and linked WORM entries are visible; otherwise keep the result RED and skip the success claim.

## Daytona/TrueForge posture (free-tier verified 2026-12-03)

- TrueForge: MIT repo, fully self-hostable (agent registry, sessions, sandbox-as-tool); only multi-user/RBAC/AI-gateway need cloud. Steal patterns (typed contracts, 120s gates, prepare-checkpoint-apply, single destructive tool), not the platform.
- Daytona: $200 one-time free credits, no card; 30×2min CPU sandboxes ≈ $0.16 total. Local `tempfile` sandbox is DEFAULT (zero setup, offline); Daytona behind the same provider interface, enabled only if keys exist by Dec 5. No live Daytona on the demo critical path.
- Qodo lesson applied: prepare→checkpoint→apply ordering + SQLite durability already in design; review-comment format for every BLOCK.
