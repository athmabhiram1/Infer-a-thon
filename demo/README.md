# BatonGate demo kit

Everything needed to record the submission video, in one folder. Windows + PowerShell 5. Run commands from the **repo root** of this worktree. Ports below are the ones on this machine (API 8001, web 3200); the scripts default to 8000 and 3000, so pass the ports.

## What is in here

| Path | Purpose |
|---|---|
| `00-preflight.ps1` | Read-only PASS/WARN/FAIL table. Exit code 1 on any FAIL. Prints no secrets. |
| `01-start.ps1` | Starts API container, prewarms SIE models, builds and starts the web app. Safe to re-run. **Not executed in the kit build** (it would collide with the running stack); parsed and read only. |
| `02-make-bundles.ps1` | Regenerates `bundles/` from the live API and verifies each file for real. |
| `03-sie-proof.ps1` | Read-only terminal view of loaded SIE models and recent SIE metering, for the "SIE proof" beat. |
| `SCRIPT.md` | Timed 90 s script and 3 min cut: voiceover plus exact on-screen actions, tab URLs. |
| `CHECKLIST.md` | Pre-record checklist, what to do when a call is slow, fallbacks. |
| `EXPECTED-RESULTS.md` | Every measured outcome with timestamps. |
| `prs.md` | PR links to paste into the Cockpit, with measured verdicts. |
| `diffs/` | Real diffs (LF, hash-identical to the manifest), `README.md` with provenance and measured verdicts, `measured/` raw API responses. |
| `sre/` | The three YAML files behind the SRE page sample, expected result, how to enable approval. |
| `bundles/` | Decision bundles (GREEN, RED, tampered), run evidence (live, forged), `EXPECTED.md`. Committed, valid only while this machine's ledger persists. |
| `90sec.sh` | Optional bash runner that gates the real diffs in a terminal (about 4 SIE runs). Syntax-checked only. |
| `.gitignore`, `.gitattributes` | `*.log` ignored. `* -text` keeps Git from converting diffs and bundles to CRLF on Windows. |

## Quick start (3 steps)

```powershell
# 1. Start everything (API :8001, web :3200). Needs Docker running and .env with SIE_API_KEY.
powershell -ExecutionPolicy Bypass -File demo\01-start.ps1 -ApiPort 8001 -WebPort 3200

# 2. Check it. Must end with "All checks passed". Pass -EnvFile if your .env is not at the repo root.
powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1 -ApiPort 8001 -WebPort 3200

# 3. Refresh the Verify-page files, then follow SCRIPT.md.
powershell -ExecutionPolicy Bypass -File demo\02-make-bundles.ps1 -ApiPort 8001
```

If the stack is already running (as it is on this machine) skip step 1.

## Recording order

Record each beat as its own take, in this order (`SCRIPT.md` has the words and clicks):

1. Overview (`/`)
2. Cockpit, PR link, **GREEN** (fastapi#16802)
3. Cockpit, PR link, **RED** (fastapi#11560): `why[0]`, six-station line, source line with head sha
4. Cockpit, pasted cart diff, **YELLOW**, remediation, re-check to **GREEN**
5. SRE, load sample, check, **RED**. Approval only if approvers are configured.
6. **SIE proof** (10 s): Models page, metering row, raw `/v1/models`
7. Verify: PASS, tamper to FAIL, forged evidence FAIL
8. Ledger: Verify chain, CHAIN VALID
9. Evals: read the caption and numbers as served

## Superlinked's requirements

| Requirement | Where it is met |
|---|---|
| Video visibly shows SIE working | Beat 6 in `SCRIPT.md`, plus the GREEN/RED gates (4 to 5 s of real SIE calls each), and `03-sie-proof.ps1` for the terminal view. |
| README lists SIE models and where they run | Root `README.md`, section "SIE model use". All models run on **SIE Serverless** (`https://api.superlinked.com`, called with `SIE_API_KEY`). The optional local CPU `sie` service cannot run these models. **The root README's "Live status" column is stale, see Known gaps.** |
| Code calls SIE | `src/gate/sie_client.py` (score, extract, chat_completions, encode via the `sie_sdk` client), `src/freezer/leak.py` (encode), `src/gate/freeze_leak.py` (extract + guard), `src/gate/narrate.py`, `src/gate/decide.py`, `src/agent/llm.py`. |

## Troubleshooting

| Problem | Fix |
|---|---|
| **Docker not running** (preflight: "Docker engine FAIL") | Start Docker Desktop, wait until it says running, re-run preflight. |
| **Port 3000 is taken by another app** | On this machine port 3000 is a different project (CareSetu). Use another port: `-WebPort 3200`. Preflight reports "this port serves a different app" with its page title. Do not stop that project. |
| **Port 8000 is taken** | Use `-ApiPort 8001`. `01-start.ps1` sets `BATONGATE_API_PORT` for compose. The web app proxies to the API port given when it was **built** (`BATONGATE_API_URL`), so rebuild the web app (`-RebuildWeb`) if you change the API port. |
| **Prewarm needed after every API restart** | `/healthz` shows `loaded:false` and `POST /gate` answers a RED "prewarm readiness receipt missing". The receipt is tied to the API's startup id, so any container restart or recreate invalidates it. Fix: `$env:BATONGATE_HEALTHZ_URL='http://localhost:8001/healthz'; py -3.12 scripts\prewarm.py` (about 2 s warm, up to 40 s cold). `01-start.ps1` does this when `loaded` is false. |
| **GitHub quota** | Unauthenticated limit is 60 requests per hour per IP, 2 per new PR. Preflight shows what is left (that call is free). If exhausted: paste `diffs\fastapi-16802-clean.diff` / `fastapi-11560-risky.diff` into the Paste diff tab (same verdicts), or wait for the reset time, or set `GITHUB_TOKEN` in `.env` (read-only fine-grained token, never on screen) and recreate the container. The API container reports the token as unset right now. |
| **Windows BOM in JSON files** | PowerShell 5 `Out-File -Encoding utf8` and `Set-Content -Encoding UTF8` write a BOM (`EF BB BF`); posting such a file straight to `/v1/verify` returns HTTP 400 (tested). The files in `bundles/` have no BOM. If you save your own, use `[IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding($false)))`. `Set-Content` without `-Encoding` also writes no BOM on PS 5 but uses the ANSI code page. |
| **SIE cold start 503** | First calls after idle may return 503 PROVISIONING; the SDK retries. Prewarm waits it out. If a recorded gate shows RED with a `guard:` error, SIE did not answer; that is designed fail-closed behaviour, not a finding. Prewarm again and retake. |
| **Verify says FAIL on `ledger-entry` for a file that should PASS** | The ledger was reset or the API points at another ledger directory. Run `02-make-bundles.ps1`. |
| **SRE page says "Approval disabled"** | Approver env is not configured (HTTP 503). Add the three lines in `sre/README.md` to `.env`, recreate the container, prewarm again. Or skip the approve beat. Preflight "SRE approval" row shows the state (INFO). |
| **Web page blank or "API offline" chip** | `docker ps` shows the container? `00-preflight.ps1` row "Web proxy to API" tells you whether the web app can reach it. |
| **PowerShell refuses to run scripts** | Use the `-ExecutionPolicy Bypass -File ...` form shown above. |

## What to say vs what is on screen

| Say | On screen (source of truth) | Do not say |
|---|---|---|
| "SIE models give signals, Python decides." | Fail-closed band on Overview; `why[]` reasons in the Cockpit. | "The model decided". |
| "Four seconds, real SIE calls." | Latency field in the result; metering rows in Recent decisions. | A dollar cost. Cost reads "not metered" (SIE reports credits). |
| "Blocking reason comes first." | First `why[]` line, e.g. `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | That FastAPI returns 200 for an empty bearer token. Only a static finding in the fetched diff. |
| "Pinned to the exact commit." | Source line `fastapi/fastapi#11560 @ e6ed103` | A SHA other than the one on screen (an open PR's head can move). |
| "Six stations." | Station line under the columns (veto, PII extract, safety guard, leak scan, route/rerank, policy). Skipped stations are shown as skipped. | That every station runs on every diff. A blocked diff skips later ones. |
| "Narration is advisory." | Block labelled "Narration, advisory, never decides". | Quoting the narration as the reason. |
| "A YELLOW can upgrade after a sandbox-verified test and a fresh full re-check. A RED cannot." | Remediation row (status, pytest 6 passed), Re-check result GREEN. | That remediation always works. It is a pending/unavailable state when no verified candidate exists. |
| "Synthetic inventory, no cluster." | Sample note on the SRE page. | That it touched Kubernetes. Dry-run applies nothing (`applied:false`). |
| "Six SIE models loaded on SIE Serverless." | Models page chips; `/v1/models` JSON. | That the other four configured models ran. They read "not observed". |
| "A real bundle passes; one changed field fails on the digest." | Verify results listing `digest` (and `verdict-match`) failed. | "Signed". The `signature` check is a warning because bundles are unsigned. |
| "Hash chain verifies end to end." | CHAIN VALID on the Ledger page. | Any entry count you did not read off the page. |
| "34 of 37 on our own labelled cases, live." | Evals caption and tiles, exactly as served. | "91.9 percent accuracy" as a general claim. Labels are ours, partly synthetic, and some were corrected. |
| `served_by` | Shows `local` for every call (copied from SIE metadata). | Any explanation of where that is. Point at `credits_charged` and token counts instead. |

## Known gaps found while building this kit (nothing outside `demo/` was changed)

- Root `README.md`, `docs/DEMO-SCRIPT.md` and `docs/SUBMISSION.md` are stale: they say narrate/decide/leak scan are not wired, that the latest `/gate` failed closed, that `bash demo/90sec.sh` uses synthetic one-liners, and that `web/` is "inherited and not modified". The Superlinked-facing README table should be updated before submitting: all six prewarmed models are called live, and `/gate` verdicts succeed. The old 90sec.sh was replaced here with a version that uses the real diffs.
- `docs/API-CONTRACT.md` says the base URL is port 8001 in its header but `docs/RUNBOOK.md` says 8000. The scripts take `-ApiPort`.
- `GET /v1/models/{id}/status` returns `unknown` for models that `/v1/models` lists as `loaded` (per-process probes versus the prewarm receipt). Use `/v1/models`.
- `served_by` is `local` on all calls.
- The SRE approve and re-gate path, `01-start.ps1`, `90sec.sh` and the 16849 PR link were not exercised end to end.
