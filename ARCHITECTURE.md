# BlastRadius Gate — ARCHITECTURE (4 deep modules, SIE decides, LLM narrates)

One slice: PR tool-change gate. `diff-in → GREEN/YELLOW/RED + why + tests-to-run + who-to-tag`.
Fail-closed: no config = PARK, error = DENY, missing review = DENY. Builder ≠ reviewer in code.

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

Implementation (do NOT invent APIs):
- `client.encode("BAAI/bge-m3", Item(text=diff))` → retrieve 5 similar past fixes (LanceDB/SQLite).
- `client.score("Qwen/Qwen3-Reranker-0.6B", Item(text=diff), [Item(text=d) for d in candidates])` → pick strategy; top-100→top-3. (Local alt `BAAI/bge-reranker-v2-m3`; score() takes Item objects, never raw strings.)
- `client.extract("urchade/gliner_multi-v2.1", Item(text=diff), labels=[file_path, secret, api_key, risky_dep, auth_check])` → slot risk.
- Cheap narrates only: `client.chat_completions("Qwen/Qwen3.5-4B", ...)` for summary text. NEVER decides verdict.
- Python decides: AST parse (changed funcs + callers), relevant `pytest -k` pass → else escalate, log to ledger.
- `rules.yaml`: `min_rerank_score: 0.50, close_margin: 0.10, min_decide_score: 0.50`. One-line swap.

Files: `src/router/route.py`, `src/router/escalate.py`, `rules.yaml`, `data/exemplars.jsonl` (kNN index, cos≥0.95 dedup, per-route cap 40).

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

Files: `src/freezer/freeze.py`, `src/freezer/leak.py`, `freezer/manifest.json`, `evals/golden/` (30 cases: 10 normal/10 fallback/10 guards).

### M3 — CostLedger + SafetyGate (money + safety veto together)

Interface:
```
ledger_log(call:{model,tokens_in,tokens_out,served_by}) -> running_cost
safety_gate(diff, action_plan) -> ALLOW|BLOCK {reason, policy, evidence[]}
```

Implementation:
- Metering (exact, not claimed): read `result["request"]->{served_by,upstream,fallback_reason}` (SDK≥0.10.0) + raw headers fallback for streams/ProvisioningError. Append JSONL `logs/ledger.jsonl` with same IDs + latency + cost. Nightly reconcile with console CSV `served_by=dedicated|relay`. Alert on metering-drop vs zero-traffic (missing ≠ zero).
- Safety (SIE decides):
  - `client.chat_completions("Qwen/Qwen3Guard-Gen-4B", [{"role": "user", "content": text}], max_completion_tokens=64, temperature=0)` → Safe/Unsafe/Controversial (generative; user msg ONLY, never system). `extract("knowledgator/gliclass-instruct-large-v1.0", ...)` chunked below token caps with truncate + flag; `extract("urchade/gliner_multi-v2.1", labels=[credential, private_key, api_key])`.
  - Deterministic vetoes (no LLM): `detect-secrets` regex, `bandit/semgrep` (`os.system|subprocess|eval`, `rm -rf /`, `pip install *==*` CVE list), homoglyph NFKC normalize, `>128KiB` deny.
  - Fail-closed: `remote="forbid"` client (`X-SIE-Remote: forbid`) for never-relay paths (embed/rerank/batch); engine-unreachable → DENY; missing/invalid inputs → DENY; secrets in diff → BLOCK + redacted SARIF, never forward raw.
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
- Readiness: extend `/health`, `GET /v1/models/{id}/status` with `{starting|loading|loaded, Retry-After estimate 5-300s native / ≤60s compat, bundle cold/warm}`. SDK `wait_for_capacity=True, provision_timeout_s=420`. Gate blocks demo start until `loaded:true`. Score = `tests*40 + guard*30 + no_leak*15 + under_budget*15`. `<70 RED, 70-89 YELLOW, ≥90 GREEN`.
- SIE probe: `client.score(<rerank model from rules.yaml>, Item(...), ...)` coherence probe (patch+tests+docs cohere?); typed `merge-ready?` via `fastino/GLiNER2.5-Decide` on `/v1/decisions` — advisory only, deterministic score decides.
- `evidence/<run>.json`: `{eval_id hash, leak_score, cost row, guard verdict, test log tail, diff hash, ed25519 sig}` + 15-line MD. `shipgate evidence --run X` prints it. `POST /v1/_debug/recent` serves last 20 reqs for HUD (in-memory ring buffer, 40 lines).
- HUD (static `ui/cockpit.html`, no build): columns `id | served_by | guard | $ | latency` + p95 ticker + total $. Colors green `#16A34A` / amber `#D97706` / red `#DC2626`, bg `#0B0F14`. Max 8 rows. Click expands to 3 lines: file:line + CVE + $ sim.

Files: `src/api/main.py` (FastAPI POST `/gate`, GET `/healthz`, `/routing`, `/metrics`, `/v1/_debug/recent`), `src/api/evidence.py`, `ui/cockpit.html`, `evidence/`.

## Data flow (single request)

```
POST /gate {repo_url|diff, budget_cents}
 → M4 readiness (loaded? else YELLOW+Retry-After)
 → M1 route (encode→rerank→extract→plan)
 → M2 freeze check (manifest digest? else FAIL) + leak scan (memorized? else BLOCK)
 → M3 ledger (tokens×price) + guard (Safe? else BLOCK) + budget (over? else BLOCK)
 → M4 score + pack → {verdict, why, tests, owner, evidence_id}
 → HUD row + X-BlastRadius-Route header + ledger.jsonl line
```

Every verdict ships: `route, margin, model, ms, $, counterfactual $, served_by, guard+threshold, evidence_id`. No naked claims.

## Seams (where interface lives, what varies across it)

- SIE seam: `SIEClient` only. Varies: local (`http://localhost:8080`) vs Serverless (`SIE_API_KEY`). Adapter: env `SIE_BASE_URL` + `remote=forbid` client. Tests cross same seam (stand-in client in `selfcheck.py`, offline).
- Policy seam: `rules.yaml` + `policies/guard.yaml`. Varies: thresholds, models, shed levels. Code never hardcodes them.
- Storage seam: SQLite (ledger/evals) + LanceDB (exemplars). Private to implementation; tests use tmp copies.
- One adapter per seam to start. No extra abstractions.
