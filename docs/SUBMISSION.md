# Submission checklist (human steps marked HUMAN)

## 1. SIE usage evidence (what code calls what)

| Role | Model | SDK call | File | On `/gate`? |
|---|---|---|---|---|
| rerank | `Qwen/Qwen3-Reranker-4B` | `score()` | `src/gate/sie_client.py`, `src/gate/router.py` | yes (advisory) |
| pii_ner | `fastino/gliner2-large-v1` | `extract()` | `src/gate/freeze_leak.py` | yes |
| guard_qwen | `Qwen/Qwen3Guard-Gen-4B` | `chat_completions()` | `src/gate/sie_client.py`, `src/gate/freeze_leak.py` | yes |
| remediate | `Qwen/Qwen3.8-27B-FP8` | `chat_completions()` | `src/agent/llm.py` | on YELLOW only, never changes verdict |
| embed | `BAAI/bge-m3` | `encode()` | `src/freezer/leak.py` | no (module + tests) |
| narrate | `Qwen/Qwen3.5-4B` | `chat_completions()` | `src/gate/narrate.py` | no (module + tests) |
| decide | `fastino/GLiNER2.5-Decide` | `/v1/decisions` | `src/gate/decide.py` | no (module + tests) |

Full table with live status: README "SIE model use". Recorded live runs: prewarm of 6 models (38 s), rerank/extract/guard calls, leak-scan bge-m3 check. Not run live: narrate, decide, remediate.

## 2. Demo video script
`docs/DEMO-SCRIPT.md` (90-second beats, provenance rules). The video must visibly show SIE calls working: prewarm output, `sie_live_demo.py` output, a `/gate` response.

## 3. Commands for the demo (PowerShell, repo root, Python 3.12)
```powershell
Copy-Item .env.example .env            # set SIE_API_KEY in .env, do not show it
docker compose up -d --build --wait    # API on http://localhost:8000 (BATONGATE_API_PORT to change)
python scripts/prewarm.py              # real SIE call per /gate model
python scripts/sie_live_demo.py        # live score() proof, sanitized JSON
python scripts/gate_ci.py fixtures/prs/fastapi-11560-risky.diff   # live /gate
bash demo/90sec.sh                     # 90-second runner (exit 2 if API is down)
python scripts/run_eval.py --live      # eval against the running API
python scripts/run_eval.py             # offline eval (committed report: evals/prs/report.json)
make freeze                            # LAST, after all commits; commit only freezer/manifest.json
make verify                            # expected red until the TODOs below are done
```
`docs/RUNBOOK.md` has port, env and troubleshooting details.

## 4. TODO for the human
- [ ] HUMAN: record the demo video (SIE visibly working) and add the link.
- [ ] HUMAN: submit the form by **Dec 7**.
- [ ] HUMAN: RSVP the Kiro credits form (closes **Dec 5**).
- [ ] HUMAN: match the README opening to the problem-statement format. The Google Doc (https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8) was not readable without sign-in; the current opening was kept.
- [ ] HUMAN: set `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN` in `.env` if the SRE beat is shown. Otherwise skip that beat.
- [ ] Get one successful live `/gate` guard receipt (latest recorded run was RED, `guard:error`).
- [ ] Reach 20 metered gate verdicts in `ledger/audit.jsonl` (14 recorded at last check).
- [ ] Build evidence: `scripts/build_evidence.py --run-id <id>`; `evidence/evidence.json` does not exist yet.
- [ ] Run `python scripts/run_eval.py --live` and `scripts/sie_narrate_decide_live.py` yourself if you want live results for those; neither has a committed result.
- [ ] Decide whether leak scan, narrate and decide get wired into `/gate` (currently modules + tests only).
- [ ] Reconcile `web/` (inherited from `origin/main`) with the PLAN.md single-HUD scope.
