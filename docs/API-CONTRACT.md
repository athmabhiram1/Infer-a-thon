# BatonGate API contract

Base URL (local container): `http://localhost:8000` (the default `BATONGATE_API_PORT`). All bodies are JSON. CORS allows
`BATONGATE_CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`), methods GET/POST,
headers `Content-Type, X-Approver-ID, X-Approver-Token, X-Approval-Token`; `X-BatonGate-Route` is exposed.

No endpoint ever returns a raw diff or input text. Ledger-derived routes use a field allowlist and
may return `input_sha256` only. Unknown values are `null`, never invented.

Examples marked (live) were captured from the running container `backend-live-api-1` on 2026-12-06.
SRE examples are derived from `src/sre/api.py` (not captured; they need approver env vars).

## Existing endpoints

### GET /healthz (live)
`200 {status:"ok", loaded:boolean, startup_id:string, prewarm_roles:string[], prewarm_models:string[], warm_ms:int|null}`
`loaded` is true only when a prewarm receipt matches this process. `POST /gate` returns 503 until then.
```json
{"status":"ok","loaded":true,"prewarm_roles":["embed","rerank","pii_ner","guard_qwen","narrate","decide"],
 "prewarm_models":["BAAI/bge-m3","Qwen/Qwen3-Reranker-4B","fastino/gliner2-large-v1","Qwen/Qwen3Guard-Gen-4B","Qwen/Qwen3.5-4B","fastino/GLiNER2.5-Decide"],"warm_ms":38030}
```
(`startup_id` omitted above; it is a random string.)

### GET /v1/_debug/recent (live)
`200 {requests: Row[]}`, in-memory, last 20 verdicts, oldest first.
`Row = {id:string, verdict:"GREEN"|"YELLOW"|"RED", why:string[], served_by:string|null, cost:number|null, metering:object|null, latency:int, summary?:string, advisory?:object, source?:Source}` (`source` only for `pr_url` gates)

### GET /v1/models/{id}/status (live)
`id` may contain slashes (`BAAI/bge-m3`). Backed only by in-process probes of real SIE calls.
`200 {id, state:"loaded", loaded:true, observed_at:number(unix seconds)}` or
`200 {id, state:"unknown", loaded:false, note:string}`.
Note: this reflects probes since the API started. The list endpoint `GET /v1/models` below also uses the prewarm receipt.

### POST /gate (live)
Request: `{diff?: string (non-empty, max 128 KiB else RED), pr_url?: string, budget_cents?: int>=0 (default 20), repo_url?: string}`.
**Exactly one of `diff` or `pr_url` is required** (422 otherwise). `repo_url` without `diff` is rejected (422). Validation errors: `422 {detail:[...]}`.
With `pr_url` the server fetches the PR diff (see `POST /v1/github/pr`, same cache), gates it, and adds `source` to the response. Fetch failures are **not** verdicts: the response is the error JSON below with its status (`400 invalid_url`, `404 not_found`, `413 too_large`, `429 rate_limited | local_rate_limited`, `502 github_error | bad_diff`, `504 timeout`), nothing is written to the ledger. If the API is not ready (503) no fetch happens.
Response (`GateVerdict`):

| field | type | notes |
|---|---|---|
| verdict | `"GREEN"\|"YELLOW"\|"RED"` | decided by deterministic Python |
| why | string[] | max 8 reason codes |
| tests_to_run | string[] | |
| owner_to_tag | string | currently `""` |
| evidence_id | string | `ev_` + 12 hex |
| served_by | string\|null | shown as the SIE API reports it. `local` on a Serverless call is SIE's label, not a location claim |
| cost_usd | number\|null | the amount SIE reports; null when SIE reports none |
| cost_estimate | object\|null | separate estimate, not a bill: `{usd, basis:"list_price_equivalent", source, as_of, priced_calls, unpriced_calls}`. Unpriced calls (no price or no reported tokens) are counted, never treated as zero |
| metering | object\|null | sanitized provider calls (`calls[]` with `model`, `role`, `served_by`, `usage`, `credits_debited`). `model` and `role` are set by BatonGate from the model it requested and dropped if outside the allow-list. `/v1/decisions` responses carry no metering, so the decide call is absent |
| latency_ms | int | |
| summary | string\|null | advisory narration |
| advisory | object\|null | `{merge_ready:boolean, decision:string, confidence:number}`, advisory only |
| remediation | object\|null | on YELLOW; see below |
| stages | `Stage[]\|null` | NEW, additive, see below |
| source | `Source\|null` | present (non-null) only when the request used `pr_url`; see `POST /v1/github/pr` |

`why` order: reasons that caused the verdict come first (veto/blocking reasons, `leak:*`, budget or metering veto), then informational codes (`pii_redacted`, `lockfile_hunks_elided:N`, router reason codes). The narrator receives only the blocking codes as reasons and the informational codes separately, labelled informational.

Status codes: `200` normal (including RED verdicts); `503` prewarm receipt missing/stale (verdict RED, `why:["prewarm readiness receipt missing, stale, or invalid"]`) or ledger write failed (RED, `why` ends `"evidence write failed"`). Header `X-BatonGate-Route`: `deterministic-veto | sie-guard | prewarm-readiness`.

`remediation` (when present): `{status:"verified"|"unavailable"|..., test_file:string|null, pytest:{exit_code:int|null, passed:int, failed:int, tail:string}, patch_sha256:string|null, reason:string, proposal_id:string|null}`. The proposal id field is **`proposal_id`**; it is non-null only for a server-recorded verified proposal.

`Stage = {name:string, ms:number|null, status:"passed"|"failed"|"skipped"|"unknown"}`. Stages are timed with `time.monotonic()` around the real calls in `build_verdict`, in order: `deterministic_veto`, `guard` (PII extract + safety guard), `route`, `policy`, `leak_scan`, `remediation`, `advisory`. `ms` is null when the stage did not run (`skipped`). Remediation reports `unknown` when it returned `unavailable`. Example (live):
```json
{"verdict":"YELLOW","why":["route:quarantine margin:0.00","source_changed_without_tests","quarantine: unknown blast radius, human review required","remediation pending: verified candidate and full gate re-check unavailable"],
 "tests_to_run":["tests/test_a*.py"],"owner_to_tag":"","evidence_id":"ev_fdb99522fd1d","served_by":"local","cost_usd":null,
 "metering":{"calls":[{"served_by":"local","usage":{"input_tokens":50,"credits_charged":1},"credits_debited":1}]},
 "latency_ms":5337,"summary":"The code was marked as YELLOW because ...","advisory":{"merge_ready":false,"decision":"block","confidence":0.1505},
 "remediation":{"status":"unavailable","test_file":null,"pytest":{"exit_code":null,"passed":0,"failed":0,"tail":""},"patch_sha256":"1673b77f...","reason":"remediation pending: no target project tree for this diff","proposal_id":null},
 "stages":[{"name":"deterministic_veto","ms":0.7,"status":"passed"},{"name":"guard","ms":2312.9,"status":"passed"},{"name":"route","ms":276.9,"status":"passed"},
           {"name":"policy","ms":0.0,"status":"passed"},{"name":"leak_scan","ms":979.6,"status":"passed"},{"name":"remediation","ms":19.2,"status":"unknown"},{"name":"advisory","ms":1747.9,"status":"passed"}]}
```
(`metering` shortened. Captured before per-call `model`, `role` and `cost_estimate` existed, and before `remediation` was mapped to `unknown`; it then showed `failed`.) The `stages` field is absent from the ledger; it is response-only. When the API short-circuits (503 not-ready) `stages` is `null`.

### POST /gate/recheck
Request: `{diff: string (required), proposal_id: string (required, 1..64 chars), budget_cents?: int>=0 (default 20)}`.
Response and status codes: same `GateVerdict` as `/gate`. A YELLOW becomes GREEN only when `proposal_id` names a proposal this server recorded as `verified` for the same diff (patch SHA-256 match) and a fresh full gate is not RED. Otherwise the fresh gate verdict is returned with an added `why` note `"recheck: proposal unknown, unverified, or for a different diff"`. Never upgrades RED.

### GET /routing
`200 {policy:string, cutoff:number, burst_cutoff:number, route_threshold:number, rerank_margin:number, pools:string}`; `503 {detail}` if rules.yaml unreadable.

### POST /sre/check
Request: `{webhook_yaml:string, services_yaml:string, endpointslices_yaml:string}` (each min length 1).
`200 {evidence_id:"ev_sre_<16 hex>", verdict:"GREEN"|"YELLOW"|"RED"|"PARK", findings:Finding[], dry_run:{applied:false, actions:[{action:string, value?:string, applied?:boolean}]}}`. Header `X-BatonGate-Route: sre`.
`Finding = {webhook:string, missing_backend:boolean, failure_policy:string, cert_ok:boolean, blast_radius_rules:array, excluded:boolean, verdict:"GREEN"|"YELLOW"|"RED"|"SKIP", reasons:string[], parse_error:string|null}`. Appends an `sre.check` ledger row. Read only; nothing is applied.

### POST /sre/approve
Headers (required): `X-Approver-ID`, `X-Approver-Token`. Request: `{evidence_id:string, approved:boolean}`.
`200 {evidence_id, approver_id, approval_token:string, expires_in_seconds:120}`; the token is also in response header `X-Approval-Token`; header `X-BatonGate-Route: sre-approval`. Expiry field: **`expires_in_seconds`** (value of `APPROVAL_TTL_SECONDS`, 120).
Errors (`{detail:string}`): `503` approver identities/credential not configured; `403` reviewer authentication failed, builder and reviewer identical, or `approved:false` ("approval declined"); `409` evidence is not an approvable (RED/YELLOW, builder-recorded) SRE check or an active approval already exists. Every denial is written to the ledger.

### POST /sre/re-gate
Headers (required): `X-Approval-Token` (from /sre/approve), `X-Approver-ID`, `X-Approver-Token`. Request: the `/sre/check` body plus `evidence_id:string`.
`200 {evidence_id, verdict, findings:Finding[]}`; header `X-BatonGate-Route: sre-regate`. The token is single use and bound to the evidence id and input digest. Errors: `403 {detail}` (bad/expired/reused token, digest mismatch, auth failure), `503` not configured.

## New read-only endpoints

### GET /v1/decisions (live)
Query: `limit` int 1..200 (default 50, else 422), `before_seq` int>=0 optional. Source: `ledger/audit.jsonl` (`BATONGATE_AUDIT_LOG`), `gate.verdict` rows only, newest first.
`200 {items:Decision[], next_before_seq:int|null, head_hash:string|null}`. Pass `next_before_seq` as `before_seq` for the next page; it is null on the last page. `head_hash` is the chain tip over all ledger rows (not only gate rows), null if the ledger is empty.
`Decision = {seq:int, evidence_id:string, verdict:string, why:string[], served_by:string|null, cost_usd:number|null, latency_ms:number|null, input_sha256:string|null, entry_hash:string, prev_hash:string, ts?:string, source?:LedgerSource}`. `LedgerSource = {type:"github_pr", url:string, owner:string, repo:string, number:int, head_sha:string}` is present only for gates made with `pr_url` (the ledger never stores the diff or any token). `ts` is present only when the ledger entry carries one; current gate entries do not, so the UI must tolerate its absence. Missing ledger returns an empty list.
```json
{"items":[{"seq":42,"evidence_id":"ev_f090c0d10628","verdict":"YELLOW","why":["route:quarantine margin:0.00","source_changed_without_tests"],"served_by":"local","cost_usd":null,"latency_ms":12693,
  "input_sha256":"112f34c2...","entry_hash":"8beef21b...","prev_hash":"20b6836b..."}],"next_before_seq":41,"head_hash":"7e4afbaa..."}
```

### GET /v1/decisions/{evidence_id} (live)
`200` one `Decision` plus `prev` and `next`: `{evidence_id, seq, entry_hash}|null` (neighbors among gate decisions, older and newer). If an evidence id appears more than once (same diff and verdict), the latest is returned. Unknown id: `404 {detail:"decision not found", evidence_id}`.
```json
{"seq":42,"evidence_id":"ev_f090c0d10628","verdict":"YELLOW","why":["..."],"served_by":"local","cost_usd":null,"latency_ms":12693,"input_sha256":"112f34c2...","entry_hash":"8beef21b...","prev_hash":"20b6836b...",
 "prev":{"evidence_id":"ev_60e497680831","seq":41,"entry_hash":"20b6836b..."},"next":null}
```

### GET /v1/ledger/verify (live)
Runs `src.ledger.worm.verify_detail` in process (same checks as `scripts/verify_chain.py`, which uses `worm.verify`).
`200 {valid:boolean, entries:int, head_hash:string|null, broken_at_seq:int|null, reason:string|null}`. A broken chain still returns 200 with `valid:false`, `broken_at_seq` set (0-based `seq` of the first bad row), `head_hash:null`, and a `reason`. Missing or empty ledger: `valid:false`, `entries:0`, `reason` set.
```json
{"valid":true,"entries":44,"head_hash":"7e4afbaa0a6263d6f6bbb67ebf2ae3dd467699f866accd8ca9e810eb1c166176","broken_at_seq":null,"reason":null}
```

### GET /v1/evals/latest (live)
Serves the report with the newest `generated_utc` among `evals/prs/live/report.json` and `evals/prs/report.json` (live wins ties). `404 {detail:"no eval report found"}` if neither is readable.
`200 {mode:"live"|"offline", generated_utc:string, verdict_match:int, verdict_match_rate:number, n:int, latency_ms:{p50:number|null,p95:number|null}, cost_usd:{metered_rows:int, unknown_rows:int, total_known:number|null}, confusion_expected_by_actual:{[expected]:{GREEN:int,YELLOW:int,RED:int}}, rows:Row[], rows_truncated:boolean, source:"live"|"offline"}`.
`Row = {id, set, expected, actual, match:boolean, latency_ms:number|null, cost_usd:number|null, why:string[]}`. Rows are capped at 500, `why` at 16 items of 300 chars. `cost_usd.total_known` null means not metered.
Live example (rows shortened to one):
```json
{"mode":"live","generated_utc":"2026-12-06T03:20:07Z","verdict_match":34,"verdict_match_rate":0.9189,"n":37,"latency_ms":{"p50":3662.35,"p95":5611.13},
 "cost_usd":{"metered_rows":0,"unknown_rows":37,"total_known":null},
 "confusion_expected_by_actual":{"GREEN":{"GREEN":2,"YELLOW":0,"RED":0},"YELLOW":{"GREEN":0,"YELLOW":16,"RED":3},"RED":{"GREEN":0,"YELLOW":0,"RED":16}},
 "rows":[{"id":"golden-00","set":"golden","expected":"YELLOW","actual":"YELLOW","match":true,"latency_ms":4737.38,"cost_usd":null,"why":["pii_redacted","..."]}],"rows_truncated":false,"source":"live"}
```

### GET /v1/models (live)
`200` a JSON array (one item per `models:` entry in `rules.yaml`, same order):
`{id:string, role:string, sie_call:string|null, group:"gate"|"advisory"|"script"|"configured", purpose:string, code_path:string|null, status:"loaded"|"not_observed"|"unknown", last_probed_utc:string|null}`.
- `status:"loaded"`: the model id is in the valid prewarm receipt for this API process (`last_probed_utc` = receipt `created_at`), or a real guard call recorded it in `_MODEL_PROBES`.
- `not_observed`: a valid receipt exists but does not list the model.
- `unknown`: no valid receipt and no probe (for example before prewarm).
Status is matched by model id, so `extract_ner` (same id as `pii_ner`) shares `pii_ner`'s status. Groups: gate = `rerank, pii_ner, guard_qwen, embed`; advisory = `narrate, decide`; script = `rerank_cheap_alt, remediate`; configured = `guard_granite, classify, extract_ner`.
```json
{"id":"Qwen/Qwen3-Reranker-4B","role":"rerank","sie_call":"score()","group":"gate","purpose":"Advisory route reranking of AST candidates","code_path":"src/gate/sie_client.py, src/gate/router.py","status":"loaded","last_probed_utc":"2026-12-06T03:17:28.538940+00:00"}
```
Live result after prewarm: embed, rerank, pii_ner, extract_ner, guard_qwen, decide, narrate `loaded`; rerank_cheap_alt, guard_granite, classify, remediate `not_observed`.

### GET /
Index JSON `{service:"BatonGate", endpoints:{"<METHOD> <path>": "<description>"}}` lists the new routes. (`/sre/*` routes are not listed there.)

## Gate a GitHub PR by link

### POST /v1/github/pr
Request: `{"url": "https://github.com/OWNER/REPO/pull/N"}`. Accepted forms: `https://github.com/{owner}/{repo}/pull/{n}` (host `github.com` or `www.github.com`, https only) optionally followed by `/files`, `/commits`, `/checks`, a trailing `/`, `.diff`, `.patch`, a query or a `#fragment`; also `owner/repo#123` and `owner/repo/pull/123`. Owner `[A-Za-z0-9-]{1,39}`, repo `[A-Za-z0-9._-]{1,100}`, number 1..1000000000, URL at most 300 characters. Userinfo, ports, other hosts, `..`, `%` escapes, whitespace/control/non-ASCII characters are rejected. The GitHub API URL is built only from the validated parts.

The server calls GitHub twice (metadata with `Accept: application/vnd.github+json`, then the diff with `Accept: application/vnd.github.diff`), streams the diff and stops at the gate's 128 KiB limit. `GITHUB_TOKEN` (optional env var) is sent only to `api.github.com` and is never logged or returned. Without it GitHub allows 60 requests per hour; with it 5,000, and private repos become readable. Results are cached in memory for 5 minutes (64 entries, keyed by `owner/repo/number`, lowercase).

`200`:
```json
{"source":{"type":"github_pr","url":"https://github.com/fastapi/fastapi/pull/16802","owner":"fastapi","repo":"fastapi","number":16802,
           "head_sha":"<40 hex>","base_ref":"master","head_ref":"some-branch"},
 "pr":{"title":"...","author":"login","state":"open|closed|merged","draft":false,"additions":10,"deletions":2,"changed_files":3,"commits":1,
       "created_at":"2026-01-01T00:00:00Z","merged_at":null},
 "diff":"diff --git a/... (unified diff text)","diff_bytes":3852,"cached":false,
 "rate_limit":{"limit":60,"remaining":57,"reset_epoch":1796000000}}
```
`rate_limit` is `null` when GitHub sent no rate-limit headers. `title` is capped at 200 chars with control characters removed. `Source = {type, url, owner, repo, number, head_sha, base_ref, head_ref}` (also returned by `POST /gate` with `pr_url`).

Errors, always `{"error":{"code":string,"message":string, ...extra}}`:

| status | code | extra fields | when |
|---|---|---|---|
| 400 | `invalid_url` | | URL not accepted by the rules above |
| 404 | `not_found` | | PR missing, or private repo without `GITHUB_TOKEN` |
| 413 | `too_large` | `diff_bytes:int\|null, limit_bytes:131072, changed_files:int\|null, additions:int\|null, deletions:int\|null` | more than 300 files, more than 6000 changed lines, GitHub 406/422, or body over 128 KiB (`diff_bytes` null when not measured) |
| 429 | `rate_limited` | `reset_epoch:int\|null, token_configured:boolean` | GitHub quota exhausted or secondary limit |
| 429 | `local_rate_limited` | `retry_after_seconds:int` | more than 20 requests per minute from one client (this route and `/gate` with `pr_url`) |
| 502 | `github_error` | | other GitHub status, malformed metadata, unexpected redirect, network failure |
| 502 | `bad_diff` | | body is not UTF-8 or not a unified diff (needs `diff --git` or `--- ` headers) |
| 504 | `timeout` | | GitHub did not answer within 15 s per request (20 s total) |

Body validation errors (missing `url`) are `422 {detail:[...]}`.

### POST /gate with pr_url
```json
{"pr_url":"https://github.com/fastapi/fastapi/pull/16802","budget_cents":20}
```
Response: the usual `GateVerdict` plus
```json
"source":{"type":"github_pr","url":"https://github.com/fastapi/fastapi/pull/16802","owner":"fastapi","repo":"fastapi","number":16802,
          "head_sha":"<40 hex>","base_ref":"master","head_ref":"some-branch"}
```
The WORM ledger entry gets `"source":{"type","url","owner","repo","number","head_sha"}` (no diff, no token), also returned by `GET /v1/decisions` and `GET /v1/decisions/{id}` and in `GET /v1/_debug/recent` rows.

## Ledger-authenticated verification

The server WORM ledger is the trust root. Nothing a file claims about itself is believed. All three routes share a per-IP limit of 30 requests/minute (`429` + `Retry-After: 60`). Responses never contain the diff, API keys, or free-form client strings.

### GET /v1/decisions/{evidence_id}/bundle (live)
A real `batonGate/v1` bundle built from the ledger entry with `pack()` + `sign()`. `404 {"detail":"decision not found"}` for an unknown id.
```json
{
  "$schema": "batonGate/v1",
  "decision_id": "ev_9d1c...",
  "policy_hash": "<sha256 of policies/guard.yaml | 'missing'>",
  "parent_evidence_id": "ev_prev... | null",
  "verdict": "GREEN|YELLOW|RED",
  "reasons": ["..."],
  "served_by": "sie | null",
  "cost_usd": 0.0012,
  "diff_sha256": "<ledger input_sha256>",
  "ledger": {"seq": 12, "entry_hash": "<hex>", "prev_hash": "<hex|GENESIS>", "input_sha256": "<hex>"},
  "source": {"type": "github_pr", "url": "...", "owner": "...", "repo": "...", "number": 1, "head_sha": "..."},
  "payload_digest": "<sha256 over every key except payload_digest and signature>",
  "signature": {"unsigned": true, "reason": "cosign-not-found (offline fallback, no signature fabricated)"}
}
```
`parent_evidence_id` is the previous gate decision's id (`null` for the first). `source` appears only when the ledger entry has one. `diff_bytes` is not present (the diff is never held). `signature.unsigned:false` carries a cosign bundle when cosign is installed.

### GET /v1/evidence/run (live)
Run evidence built at request time from the real ledger and `logs/prewarm.json` (same collector as `make evidence`).
```json
{
  "run_id": "live-<first 12 of head_hash>",
  "sie_server": {"base_url": "https://host[:port]", "reachable": true, "mode": "explicit|serverless|local-default",
                 "image": null, "image_digest": null, "sdk_version": null, "manifest_digest": null},
  "models": [{"role": "embed", "model_id": "BAAI/bge-m3", "warm_ms": 99}],
  "guards": [{"role": "guard_qwen", "model_id": "Qwen/Qwen3Guard-Gen-4B", "ledger_verdicts": {"GREEN": 2, "RED": 1}}],
  "metering_sample": {"...": "latest gate.verdict metering row, or null"},
  "worm": {"path": "ledger/audit.jsonl", "entries": 40, "chain_valid": true, "head_hash": "<hex>"},
  "demo": [{"action": "GREEN", "seq": 3, "entry_hash": "<hex>", "ledger_action": "gate.verdict", "evidence_id": "ev_..."}],
  "warm_ms": 1891,
  "verdict": "PASS|FAIL",
  "notes": ["present only when something is missing, e.g. 'no SRE entry in the ledger (required demo action)'"]
}
```
`verdict` is `PASS` only when the chain is valid, GREEN, RED and SRE entries exist in the ledger, and the receipt supplies `warm_ms`. `base_url` is scheme://host only (no credentials, path or key).

### POST /v1/verify (live)
Body: any JSON object, at most 1 MB. `400` for non-JSON or a non-object body, `413` for an oversize body.
```json
{
  "pass": false,
  "kind": "decision-bundle | run-evidence | unknown",
  "verified_against": "ledger",
  "checks": [{"id": "digest", "label": "Payload digest recomputed on the server", "status": "pass|fail|warn|skip", "detail": "..."}],
  "summary": "FAIL: 1 check(s) failed: digest"
}
```
`pass` is true only when no check is `fail` AND the ledger cross-checks ran (a bundle absent from the ledger fails). Kind is `decision-bundle` when the body has `decision_id` or `$schema`, `run-evidence` when it has `run_id` and `worm`, else `unknown` (always fail).

Decision-bundle check ids: `structure`, `schema`, `digest`, `signature` (`warn` when unsigned: flagged, not failed), `ledger-entry`, `verdict-match`, `content-match` (reasons, cost_usd, served_by), `ledger-link` (entry_hash, prev_hash, diff_sha256, seq), `ledger-chain`, `parent-link`.

Run-evidence check ids: `structure` (via `validate_run_evidence` against the server ledger), `worm-path`, `worm-entries`, `worm-head` (the ledger entry at the claimed count has `entry_hash == head_hash`), `chain-valid`, `verdict-consistent`, `demo-actions`, `evidence-populated` (models and guards non-empty), `run-verdict` (a self-declared FAIL run does not pass).
