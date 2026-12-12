# BatonGate demo kit

Everything needed to record the submission video, in one folder. Windows + PowerShell 5. Run commands from the **repo root** of this worktree.

**Ports.** The defaults are API **8000** and web **3000**, and every script works with no flags. If either port is taken on your machine (on the author's machine another project once held 3000), pass `-ApiPort 8001` and/or `-WebPort 3200` to the scripts (`00-preflight.ps1` and `01-start.ps1` take both; `02-make-bundles.ps1` and `03-sie-proof.ps1` take `-ApiPort` only) and change the URLs in `SCRIPT.md`. The web app proxies to the API port it was **built** with, so rebuild the web app (`01-start.ps1 -RebuildWeb`) if you move the API.

## What is in here

| Path | Purpose |
|---|---|
| `00-preflight.ps1` | Read-only PASS/WARN/FAIL table. Exit code 1 on any FAIL. Prints no secrets (key lengths only). First rows: `API on :PORT` (flags the wrong app on the port) and `Prewarm` (`FAIL prewarm missing: run 'docker compose up prewarm'`). |
| `01-start.ps1` | Starts the API container, prewarms SIE models, builds and starts the web app. Safe to re-run. |
| `02-make-bundles.ps1` | Regenerates `bundles/` from the live API (UTF-8, no BOM, LF) and verifies each file for real. Costs no SIE credits or GitHub calls. |
| `03-sie-proof.ps1` | Read-only terminal view of the loaded SIE models and recent SIE metering, for the SIE proof beat. |
| `04-clip.ps1` | Copies one recording item (PR link, cart diff, fixed SRE manifests, forged evidence) to the clipboard. Prints no secrets. |
| `SCRIPT.md` | The story: 7-minute live cut (mentor slot), 90-second and 3-minute video cuts, per-beat clicks, measured timings, voiceover, fallbacks, the claims box and the judges' checklist. |
| `CHECKLIST.md` | Pre-record checklist, what to do when a call is slow, fallbacks. |
| `EXPECTED-RESULTS.md` | Measured outcomes with timestamps and the beat timing table. |
| `prs.md` | PR links to paste into the Cockpit, with measured verdicts. |
| `diffs/` | Real diffs (LF, hash-identical to the manifest), provenance, `measured/` raw API responses. |
| `sre/` | The SRE inventory: broken (RED) and fixed (GREEN) manifests, expected responses, approval setup. |
| `bundles/` | Decision bundles (GREEN, RED, tampered), run evidence (live, forged), `EXPECTED.md`. Valid only against this machine's persisted ledger. |
| `90sec.sh` | Optional bash runner that gates the real diffs in a terminal (about 4 SIE runs). |

## Quick start

```powershell
# 1. Start everything (API :8000, web :3000). Needs Docker running and .env with SIE_API_KEY.
powershell -ExecutionPolicy Bypass -File demo\01-start.ps1
# 2. Check it. Must end with "All checks passed".
powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1
# 3. Refresh the Verify-page files, then follow SCRIPT.md.
powershell -ExecutionPolicy Bypass -File demo\02-make-bundles.ps1
```
If the stack is already running, skip step 1.

## SRE approval (needed for the approve beat)

Approval is off until `.env` (repo root) has three values. Choose any values you like; the builder and approver ids must differ, and the token should be a long random string:
```
BATONGATE_BUILDER_ID=<any id>
BATONGATE_APPROVER_ID=<a different id>
BATONGATE_APPROVER_TOKEN=<any long random string>
```
Then run `docker compose up -d` (recreates the API with the new variables) and prewarm again (`demo\01-start.ps1`, or `python scripts\prewarm.py`; a recreated container invalidates the old readiness receipt). `00-preflight.ps1` row "SRE approval" turns to "approver id + token are set in the container". In the demo docs the token is only ever called "your `BATONGATE_APPROVER_TOKEN` value": type it into the password box, never show `.env`. Details and what the re-gate really proves: `sre/README.md`.

## GitHub quota (optional token)

Unauthenticated GitHub allows 60 requests per hour per IP, and a new PR link costs 2. The recording needs 4 (two PRs), a dry run another 4, and anything else on the same IP counts too. To be safe, add a read-only token for the recording: put the line `GITHUB_TOKEN=<your read-only token>` in `.env`, then `docker compose up -d` and prewarm again. The preflight row "GITHUB_TOKEN (optional)" shows `set (in container)`. Never show the token. Without a token, `00-preflight.ps1` shows the quota left (that check is free). Fallback if the quota is gone: paste `diffs\fastapi-16802-clean.diff` / `fastapi-11560-risky.diff` into the **Paste diff** mode (same verdicts, no GitHub call).

## Recording day

Order of operations:
1. **Start the stack** (`01-start.ps1`) or confirm it runs. The prewarm (one real SIE call per model) takes about 12 to 40 s on a cold SIE and about 2 s warm. Do not record during it.
2. **`00-preflight.ps1`**: must say "All checks passed". Read the GitHub quota row: need at least 12 left without a token.
3. **One throwaway gate run** in the Cockpit (the 16802 link). It warms SIE so the first recorded call is not a cold start (10 to 40 s or one 503). This run also fills Recent decisions.
4. **Regenerate bundles**: `02-make-bundles.ps1` (PASS, PASS, FAIL, PASS, FAIL, exit 0).
5. **Browser**: Chrome or Edge, a clean or private window, window 1440 x 900, zoom 100% (`Ctrl+0`), bookmarks bar hidden, no extension pop-ups. Keep the URL bar visible.
6. **Theme**: use **Light** ("Press Room", the default) for the hero and most beats, and switch to Night once, briefly (the toggle in the top bar, "Switch to Night Press theme"), if you want to show it. The choice is stored in the browser (localStorage): check by eye that it is what you want.
7. **Hide secrets**: close `.env` and any editor tab showing it. No `docker compose config`, `docker inspect`, `docker exec ... env` or `Get-Content .env` on camera.
8. **Notifications off**: Windows Focus assist or Do Not Disturb, quit chat apps, mute system sounds.
9. **Tabs**: `/`, `/cockpit`, `/sre`, `/models`, `/verify`, `/ledger`, `/evals`, and a large-font terminal outside the frame for `04-clip.ps1`.
10. **Record each beat as its own take** (see `SCRIPT.md`). Keep the raw takes until the submission is accepted.
11. **Backup take plan**: record the whole 90-second cut twice back to back. The second pass hits cached PR fetches (0.2 s, no GitHub call) and warm SIE. If a take fails, retake only that beat. If SIE or GitHub misbehaves for more than two takes, use the fallbacks in `SCRIPT.md` (pasted diffs, `diffs/measured/*.json`, `bundles/EXPECTED.md`) and say what the screen shows.

## Superlinked's requirements

| Requirement | Where it is met |
|---|---|
| Video visibly shows SIE working | `SCRIPT.md` beats 2 to 6 (live gates about 4 s, Metering JSON, Models page, `03-sie-proof.ps1`). |
| README lists SIE models and where they run | Root `README.md`, section "SIE model use": role, model id, SIE call, code path, on-the-gate-path column. All models run on **SIE Serverless** (`https://api.superlinked.com`, called with `SIE_API_KEY`). |
| Code calls SIE | `src/gate/sie_client.py` (score, extract, chat_completions, encode via the `sie_sdk` client), `src/freezer/leak.py` (encode), `src/gate/freeze_leak.py` (extract + guard), `src/gate/narrate.py`, `src/gate/decide.py`, `src/agent/llm.py` (remediation). |

## Troubleshooting

| Problem | Fix |
|---|---|
| **Docker not running** (preflight "Docker engine FAIL") | Start Docker Desktop, wait until it says running, re-run preflight. |
| **Port 3000 or 8000 taken by another app** | Preflight reports "this port serves a different app" with its page title. Use `-WebPort 3200` / `-ApiPort 8001` (see Ports above). Do not stop the other project. |
| **Prewarm needed after every API restart** | `/healthz` shows `loaded:false` and `POST /gate` answers a RED "prewarm readiness receipt missing" until prewarm is re-run (`docker compose up prewarm`). The receipt is held in API memory and tied to the API's startup id, so any Docker or API restart loses it. `01-start.ps1` prewarms when `loaded` is false (about 2 s warm, up to 40 s cold). |
| **GitHub quota** | See "GitHub quota" above. |
| **PowerShell 5 and BOM** | `Out-File -Encoding utf8` and `Set-Content -Encoding UTF8` write a BOM; posting such a file straight to `/v1/verify` returns HTTP 400. Files in `bundles/` have no BOM (checked). If you save your own, use `[IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding($false)))`. |
| **SIE cold start 503** | The first calls after idle may return 503 PROVISIONING; the SDK retries. A RED with a `guard:` error means SIE did not answer or the guard returned a real non-safe vote (the reason string cannot tell which): fail-closed behaviour, not a finding. Check `/healthz`, prewarm again and retake. |
| **Verify says FAIL on `ledger-entry` for a file that should PASS** | The ledger was reset or the API uses another ledger directory. Run `02-make-bundles.ps1`. |
| **SRE page says "Approval disabled"** | The approver variables are not in the API container (HTTP 503). See "SRE approval" above. |
| **Web page blank or "API offline" chip** | `docker ps` shows the container? The preflight row "Web proxy to API" says whether the web app can reach it. |
| **PowerShell refuses to run scripts** | Use `powershell -ExecutionPolicy Bypass -File ...` as shown. |

## What to say vs what is on screen

| Say | On screen (source of truth) | Do not say |
|---|---|---|
| "SIE models give signals, Python decides." | Fail-closed band on Overview; WHY reasons in the Cockpit. | "The model decided." |
| "About five seconds, real SIE calls." | `LATENCY_MS` in the result (about 4,100 to 4,300 ms); Metering rows in Recent decisions. | A dollar cost as billed. `cost_usd` is null (SIE reports credits). `cost_estimate` is a labelled list-price estimate; call it an estimate. |
| "The blocking reason comes first." | First WHY line, `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738`. | That FastAPI returns 200 for an empty bearer token. |
| "Pinned to the exact commit." | `Source: fastapi/fastapi#11560 @ e6ed103`. | A SHA other than the one on screen (an open PR's head can move). |
| "Six stations." | The station line (veto, PII extract, safety guard, leak scan, route and rerank, policy). Skipped stations show as skipped. | That every station runs on every diff. |
| "Narration is advisory." | "Narration, advisory, never decides". | Quoting the narration as the reason. Mentioning narration on the GREEN re-check (the panel says "no narration returned for this run"). |
| "A YELLOW can upgrade after a sandbox-verified test and a fresh full re-check. A RED cannot." | Button "Remediation proposal verified" (pytest passed; the count varies), then the GREEN re-check. Show it as a recorded clip. | That remediation always works, or any fixed pass count. |
| "Synthetic inventory, no cluster. Re-gate re-checks the same inventory." | "Not a real cluster" sample; **Load synthetic sample** gives RED `SERVICE_NOT_FOUND`; "DRY-RUN FIX . APPLIED: FALSE"; re-gate stays RED. | That the sample is GREEN, that Re-gate went GREEN, or that anything touched Kubernetes. |
| "A real bundle passes; one changed field fails on the digest." | "Payload digest recomputed on the server" fails; `verdict-match` fails. | "Signed." The `warn: Signature envelope` row shows bundles are unsigned. |
| "34 of 37 on our own labelled cases, live. 32 are synthetic prose, 5 are diffs. 0 RED cases passed." | Evals tile "34/37", caption "Live run against SIE Serverless. 2026-12-06T03:20:07Z". | "91.9 percent accuracy" as a general claim. "29/29". The offline 32/37 as an SIE ablation. |
| `served_by` | `local` on every call (SIE's own label). | Any explanation of where that is. Point at `credits_charged` and the per-call model and role. |

## Known gaps (found while building the kit; product code was not changed)

- The SRE re-gate cannot change the verdict: the token is bound to the exact input, and re-gating a fixed payload returns 403 `binding does not match`. Correct order: RED, approve, re-gate the same input (RED), apply the fix, fresh check (GREEN). The grant is a ledger entry (`approval.granted`, with the approver id and never the token), as are denials.
- A deeply nested YAML (about 500 levels) makes `/sre/check` answer HTTP 500 instead of RED. Still blocking, not shown in the video.
- `GET /v1/models/{id}/status` can say `unknown` for a model that `/v1/models` lists as loaded. Use `/v1/models`.
- The Evals page does not state which cases are "hard" or that labels were corrected; that is in the report header only.
