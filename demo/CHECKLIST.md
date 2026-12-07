# Pre-record checklist

Tick top to bottom. Items marked (auto) are covered by `00-preflight.ps1`. Ports are the defaults (API 8000, web 3000); add `-ApiPort`/`-WebPort` if you moved them. The full recording-day order is in `README.md`, "Recording day".

## 30 minutes before
- [ ] Docker Desktop running (auto).
- [ ] Stack up and prewarmed: `powershell -ExecutionPolicy Bypass -File demo\01-start.ps1` (or already running). `loaded=true` (auto). Prewarm takes about 12 to 40 s cold, about 2 s warm.
- [ ] `powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1` ends with "All checks passed". Exit code 0.
- [ ] GitHub quota at least 12 (auto, WARN below 12), or `GITHUB_TOKEN` set in `.env` (`docker compose up -d` after adding it). The video uses 4, a dry run another 4.
- [ ] The page at `http://localhost:3000` has the title "BatonGate: ..." and not another project (auto).
- [ ] SRE approval: `.env` has `BATONGATE_BUILDER_ID`, `BATONGATE_APPROVER_ID`, `BATONGATE_APPROVER_TOKEN` (any values, ids different). Preflight row "SRE approval" says the approver is set. You know your `BATONGATE_APPROVER_TOKEN` value (you type it into a password box).
- [ ] **One throwaway gate run** (the 16802 link) so the first recorded call is not a cold SIE start (10 to 40 s or one 503).
- [ ] Bundles are fresh: `demo\02-make-bundles.ps1` prints PASS, PASS, FAIL, PASS, FAIL and exits 0. Re-run after any ledger reset.

## Screen and browser
- [ ] Close `.env` and every editor tab that shows it. Never run `docker compose config`, `docker inspect`, `docker exec ... env` or `Get-Content .env` on camera. Before recording, search the screen for `SIE_API_KEY`, `GITHUB_TOKEN`, `APPROVER_TOKEN`.
- [ ] Browser zoom 100% (`Ctrl+0`). Window 1440 x 900. Bookmarks bar hidden, no extension pop-ups, clean or private window. Keep the URL bar visible.
- [ ] Theme: **Light** for the hero and most beats; show Night briefly if you want (toggle in the top bar). The choice persists in localStorage: confirm by eye.
- [ ] Windows: Focus assist or Do Not Disturb on, chat apps closed, system sounds muted.
- [ ] Terminal outside the frame: `Clear-Host`, font 18+, repo root. It runs `demo\04-clip.ps1` for each paste.
- [ ] Microphone test: record 10 seconds, play back.

## Dry run (once, with a timer)
- [ ] Walk `SCRIPT.md` end to end at speaking pace. Real waits: PR gate about 4.5 s; cart YELLOW 13 to 15 s (up to 30 s); re-check about 5.5 s.
- [ ] Every result matches `EXPECTED-RESULTS.md`. If a verdict differs, say what the screen shows and tell the repo owner; do not edit numbers silently.
- [ ] Verify page: "Tamper with it" is enabled only after a bundle is in the box. Load, Verify (PASS), Tamper, Verify (FAIL).
- [ ] SRE approval lasts 120 s and is single use. A Re-gate disables both buttons; for another try, change a box (the result resets) or reload, check again, approve again.
- [ ] The dry run adds ledger rows. That is fine; bundles from `02-make-bundles.ps1` stay valid.

## If something is slow or wrong while recording
| Symptom | Do |
|---|---|
| A gate call takes more than 10 s | Keep rolling and talk about the stations. Past 30 s: stop, `00-preflight.ps1`, retake. The cart YELLOW normally takes 13 to 15 s. |
| 503 "cold start", or RED with "prewarm readiness receipt missing" | The API restarted or SIE is provisioning. Run `demo\01-start.ps1` (it prewarms), retake. Do not present the RED as a finding. |
| GitHub "rate limit reached" | **Paste diff** mode with `demo\diffs\fastapi-16802-clean.diff` / `fastapi-11560-risky.diff`; say it is the same diff pasted. |
| SRE page says "Approval disabled" | Approver variables are missing in the container: add them and `docker compose up -d`, prewarm, or skip approve and re-gate. |
| Verify says a PASS file fails on `ledger-entry` | Ledger was reset. Re-run `02-make-bundles.ps1`. |
| Port 3000 shows another app | `01-start.ps1 -WebPort <other>` and update the tab URLs. |
| An SIE call fails with 5xx or timeout | RED with `guard:error` or similar is the designed fail-closed behaviour. Say so, retake once, then move on. |

## Fallbacks and evidence if a live take is impossible
- Text evidence (all real): `diffs/measured/*.json` (raw `/gate` responses), `bundles/EXPECTED.md` (real `/v1/verify` outcomes), `sre/expected-check.response.json` and `sre/expected-check-fixed.response.json`, `EXPECTED-RESULTS.md`.
- `web/.shots/` holds development screenshots from earlier builds. They are git-ignored and may not match the final build: do not present them as current.
- Record each beat as its own take so one failure costs one take. Keep raw takes until the submission is accepted.
- `bash demo/90sec.sh` gates the real diffs from a terminal (about 4 SIE runs) if the web UI is unavailable. Syntax-checked only.

## After recording
- [ ] Scrub the recording frame by frame at tab switches for any secret, `.env` path, token or private info.
- [ ] `git status`: nothing under `demo/` should contain a key or token. `demo\web.log` and `demo\web.err.log` are git-ignored.
- [ ] Add the video link to the submission form (docs/SUBMISSION.md section 4).
