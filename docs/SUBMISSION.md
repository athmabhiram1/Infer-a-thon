# Submission checklist (human steps marked HUMAN)

## 1. SIE usage evidence (what code calls what)

All calls go to SIE Serverless with `SIE_API_KEY`. "Live" dates come from `demo/EXPECTED-RESULTS.md` (measured 2026-12-06) unless stated.

| Role | Model | SDK call | File | On `/gate`? | Live |
|---|---|---|---|---|---|
| pii_ner | `fastino/gliner2-large-v1` | `extract()` | `src/gate/freeze_leak.py` | yes | 2026-12-06 |
| guard_qwen | `Qwen/Qwen3Guard-Gen-4B` | `chat_completions()` | `src/gate/sie_client.py`, `src/gate/freeze_leak.py` | yes | 2026-12-06 |
| embed | `BAAI/bge-m3` | `encode()` | `src/freezer/leak.py` (leak scan, `src/gate/pipeline_extras.py`) | yes (RED on contamination or error) | 2026-12-06 |
| rerank | `Qwen/Qwen3-Reranker-4B` | `score()` | `src/gate/sie_client.py`, `src/gate/router.py` | yes (advisory) | 2026-12-06 |
| narrate | `Qwen/Qwen3.5-4B` | `chat_completions()` | `src/gate/narrate.py` | advisory only, never changes the verdict | 2026-12-06 |
| decide | `fastino/GLiNER2.5-Decide` | `POST /v1/decisions` | `src/gate/decide.py` | advisory only, never changes the verdict | 2026-12-06 |
| remediate | `Qwen/Qwen3.8-27B-FP8` | `chat_completions()` | `src/agent/llm.py`, `src/agent/remediate.py` | on YELLOW only, sandboxed proposal; a verified proposal plus `POST /gate/recheck` can turn a YELLOW into GREEN | 2026-12-06 (cart fixture: `status verified`, 6 passed; the response does not echo the model id) |
| rerank_cheap_alt | `Qwen/Qwen3-Reranker-0.6B` | `score()` | `scripts/sie_live_demo.py` | no (script) | 2026-12-04 isolated smoke |

Full table: README "SIE model use". Not called: `classify`, `guard_granite`; `extract_ner` is the same model as `pii_ner`. `served_by` reads `local` on every Serverless call, so use `credits_charged` and token counts in `metering` as the proof of use, not `served_by`.

Measured on 2026-12-06 (API in Docker, SIE Serverless): prewarm of 6 models, `/healthz` `loaded true`, `warm_ms 2047`; six distinct models `loaded` on `GET /v1/models`; GREEN, YELLOW and RED verdicts from `/gate` including PR links for fastapi#16802 (GREEN) and #11560 (RED). Live eval `evals/prs/live/report.json` (2026-12-06T03:20:07Z): 34 of 37 labels matched, p50 3,662.35 ms, p95 5,611.13 ms, on our own labelled and partly synthetic cases. Earlier lane runs (2026-12-04): 6-model prewarm in 38 s, bge-m3 leak check (renamed near-duplicate 0.909 against a 0.92 threshold, passed as clean).

## 2. Demo video script

`demo/SCRIPT.md` (timed 90 s and 3 min cut), `demo/CHECKLIST.md`, and `docs/DEMO-SCRIPT.md` (claims with provenance). The video must visibly show SIE calls working: the Models page and metering row, the raw `/v1/models` JSON, and a `/gate` response. Never show `.env` or the key.

## 3. Commands for the demo (PowerShell, repo root, Python 3.12)

```powershell
Copy-Item .env.example .env            # set SIE_API_KEY in .env, do not show it
docker compose up -d --build api       # API on http://localhost:8000 (BATONGATE_API_PORT to change)
py -3.12 -m pip install -r requirements.txt  # host prewarm needs sie-sdk; or run the compose prewarm service instead (no host Python)
python scripts/prewarm.py              # after every API restart; set BATONGATE_HEALTHZ_URL if the port is not 8000
cd web; npm install; $env:BATONGATE_API_URL='http://localhost:8000'; npm run build; npm run start   # http://localhost:3000 (another app may hold 3000: npm run start -- -p 3200)
powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1    # read-only readiness table
powershell -ExecutionPolicy Bypass -File demo\02-make-bundles.ps1 # refresh the Verify-page files
python scripts/sie_live_demo.py        # optional: isolated live score() proof, sanitized JSON
python scripts/gate_ci.py fixtures/prs/fastapi-11560-risky.diff   # live /gate from the terminal
bash demo/90sec.sh                     # optional terminal runner over the real diffs (exit 2 if API is down)
python scripts/run_eval.py --live      # eval against the running API (committed result: evals/prs/live/report.json)
python scripts/run_eval.py             # offline eval (committed report: evals/prs/report.json)
make freeze                            # LAST, after all commits; commit only freezer/manifest.json
make verify                            # red until ledger/audit.jsonl and evidence/evidence.json exist (make evidence)
```

`demo/README.md` has the default ports (API 8000, web 3000; `00-preflight.ps1` and `01-start.ps1` take `-ApiPort`/`-WebPort` if yours are taken, `02-make-bundles.ps1` and `03-sie-proof.ps1` take `-ApiPort` only), the recording order and troubleshooting. `docs/RUNBOOK.md` has port, env and Docker details. Full-stack alternative to the host web build above: `docker compose up -d --build` starts api + one-shot prewarm + web (`BATONGATE_WEB_PORT` for the web host port, `BATONGATE_API_URL` is baked at web build time). Non-default API ports: `gate_ci` via `--endpoint` / `BATONGATE_URL` (full `/gate` URL, e.g. `http://localhost:8001/gate`), `run_eval.py --live` via `--url` / `BATONGATE_GATE_URL`, `90sec.sh` via `BASE=http://localhost:8001`. `GITHUB_TOKEN` is optional (raises the PR-by-link limit from 60 to 5,000 requests per hour).

## 4. TODO for the human

- [ ] HUMAN: record the demo video (SIE visibly working) and add the link.
- [ ] HUMAN: submit the form by **Dec 7**.
- [ ] HUMAN: RSVP the Kiro credits form (closes **Dec 5**).
- [ ] HUMAN: match the README opening to the problem-statement format. The Google Doc (https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8) was not readable without sign-in; the current opening was kept.
- [ ] HUMAN: set `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN` in `.env` if the SRE approval beat is shown. The approval flow was not exercised live (`POST /sre/approve` returned HTTP 503 on 2026-12-06). Otherwise skip that beat.
- [ ] Rebuild the API image (`docker compose up -d --build api`, then prewarm) to pick up the `GET /v1/models/{id}/status` fix. The container used for the 2026-12-06 measurements predates it.
- [ ] Run `make evidence` and `make freeze`, then `make verify`, after the last commit (`evidence/evidence.json` and `ledger/audit.jsonl` are not in a fresh clone).
- [ ] Optional: cosign signing is not enabled; bundles are unsigned-fallback and the ledger is the trust root. Say so if asked.
- [ ] Optional: run `scripts/sie_narrate_decide_live.py` for an isolated narrate/decide check. The wired `/gate` runs above already exercise both.
- [ ] Not exercised end to end: the SRE approve and re-gate path, `demo/01-start.ps1`, and the fastapi#16849 PR link.
