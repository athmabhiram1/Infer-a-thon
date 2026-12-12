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
| remediate | `Qwen/Qwen3.8-27B-FP8` | `chat_completions()` | `src/agent/llm.py`, `src/agent/remediate.py` | on YELLOW only, sandboxed proposal; a verified proposal plus `POST /gate/recheck` can turn a YELLOW into GREEN | 2026-12-06 (cart fixture: `status verified`, pytest passed, 6 tests in that run, the count varies; the response does not echo the model id) |
| rerank_cheap_alt | `Qwen/Qwen3-Reranker-0.6B` | `score()` | `scripts/sie_live_demo.py` | no (script) | 2026-12-04 isolated smoke |

Full table: README "SIE model use". Not called: `classify`, `guard_granite`; `extract_ner` is the same model as `pii_ner`. Each `metering.calls[]` entry carries `model` and `role`, set by BatonGate from the model it asked for. `served_by` is SIE's own label (`local` on Serverless calls) and does not show where a model ran: use `credits_charged`, `credits_debited` and token counts as the proof of use. `cost_usd` is `null`; `cost_estimate` is a labelled list-price estimate, not a bill.

Measured on 2026-12-06 (API in Docker, SIE Serverless): prewarm of 6 models, `/healthz` `loaded true`, `warm_ms 2047`; six distinct models `loaded` on `GET /v1/models`; GREEN, YELLOW and RED verdicts from `/gate` including PR links for fastapi#16802 (GREEN) and #11560 (RED). Live eval `evals/prs/live/report.json` (2026-12-06T03:20:07Z): 34 of 37 labels matched (32 of the 37 are synthetic one-line prose rows), 0 RED-labelled rows passed, p50 3,662 ms, p95 5,611 ms (a 2026-12-12 rerun gave p95 6,982 ms), on our own labelled cases. Offline suite on this branch: about 750 tests (751 passed, 2 skipped on 2026-12-12; the collected count varies slightly by environment). Earlier lane runs (2026-12-04): 6-model prewarm in 38 s, bge-m3 leak check (renamed near-duplicate 0.909 against a 0.92 threshold, passed as clean).

## 2. Demo video script

The submitted video is https://youtu.be/oZ98-LPMgBc. For the live mentor slot (7 minutes on Google Meet, demo included, about 1 minute left for questions) use the 7-minute cut in `demo/SCRIPT.md`. Also see `demo/CHECKLIST.md` and `docs/DEMO-SCRIPT.md` (claims with provenance). Show SIE working: the Models page, a metering row with model and role, and a `/gate` response. Never show `.env` or the key.

## 3. Commands for the demo (PowerShell, repo root, Python 3.12)

```powershell
Copy-Item .env.example .env            # set SIE_API_KEY in .env, do not show it
docker compose up -d --build api       # API on http://localhost:8000 (BATONGATE_API_PORT to change)
py -3.12 -m pip install -r requirements.txt  # host prewarm needs sie-sdk; or run the compose prewarm service instead (no host Python)
python scripts/prewarm.py              # after every API restart (the receipt is held in API memory); set BATONGATE_HEALTHZ_URL if the port is not 8000
cd web; npm install; $env:BATONGATE_API_URL='http://localhost:8000'; npm run build; npm run start   # http://localhost:3000 (another app may hold 3000: npm run start -- -p 3200)
powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1    # read-only readiness table; first rows: right app on the API port, prewarm present
powershell -ExecutionPolicy Bypass -File demo\02-make-bundles.ps1 # refresh the Verify-page files
python scripts/sie_live_demo.py        # optional: isolated live score() proof, sanitized JSON
python scripts/gate_ci.py fixtures/prs/fastapi-11560-risky.diff   # live /gate from the terminal
bash demo/90sec.sh                     # optional terminal runner over the real diffs (exit 2 if API is down)
python scripts/run_eval.py --live      # eval against the running API (committed result: evals/prs/live/report.json)
python scripts/run_eval.py             # offline eval (committed report: evals/prs/report.json)
make freeze                            # LAST, after all commits; commit only freezer/manifest.json
make verify-sample                     # fresh clone: verifies the committed offline sample in fixtures/seed/ (not production evidence)
make verify                            # live ledger and evidence: CHAIN UNVERIFIABLE (exit 2) until the gate has run and make evidence has been run
```

`demo/README.md` has the default ports (API 8000, web 3000; `00-preflight.ps1` and `01-start.ps1` take `-ApiPort`/`-WebPort` if yours are taken, `02-make-bundles.ps1` and `03-sie-proof.ps1` take `-ApiPort` only), the recording order and troubleshooting. `docs/RUNBOOK.md` has port, env and Docker details. Full-stack alternative to the host web build above: `docker compose up -d --build` starts api + one-shot prewarm + web (`BATONGATE_WEB_PORT` for the web host port, `BATONGATE_API_URL` is baked at web build time). Non-default API ports: `gate_ci` via `--endpoint` / `BATONGATE_URL` (full `/gate` URL, e.g. `http://localhost:8001/gate`), `run_eval.py --live` via `--url` / `BATONGATE_GATE_URL`, `90sec.sh` via `BASE=http://localhost:8001`. `GITHUB_TOKEN` is optional (raises the PR-by-link limit from 60 to 5,000 requests per hour).

## 4. Status and open items

- [x] Demo video recorded: https://youtu.be/oZ98-LPMgBc (linked from the README).
- [ ] HUMAN: confirm the submission form (due Dec 7) and the Kiro credits RSVP (closed Dec 5) were done. Nothing in the repo records either.
- [ ] HUMAN: the README opening was not matched to the problem-statement Google Doc (https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8): it was not readable without sign-in. The current opening was kept.
- [ ] For the SRE approval beat, `.env` needs `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN`. The approval flow ran through the UI on 2026-12-07 with them set. Without them `POST /sre/approve` returns HTTP 503: skip that beat.
- [ ] Rebuild the API image (`docker compose up -d --build api`, then prewarm) so the running container has this branch's metering attribution and the `GET /v1/models/{id}/status` fix. The 2026-12-06 measurements predate both.
- [ ] After the last commit: `make freeze`, `make evidence`, then `make verify` (needs the live ledger; on a fresh clone use `make verify-sample`).
- [ ] Optional: cosign signing is not enabled; bundles are unsigned-fallback and the ledger is the trust root. Say so if asked.
- [ ] Optional: `scripts/sie_narrate_decide_live.py` for an isolated narrate/decide check. The wired `/gate` runs already exercise both.
- [ ] Not exercised end to end: `demo/01-start.ps1` and the fastapi#16849 PR link.
- This is branch `feature/agent-triage`. It is not merged into `main`; `main` is the submitted version. The agent loop, the MCP server, the eval harness and the paraphrase leak cases live only on this branch.
