# PR links for the Cockpit ("GitHub PR link" mode)

Paste into the Cockpit, press **Fetch PR**, then **Run gate**. The three links are also offered as buttons under "REAL PRS TO TRY". Clipboard helpers: `demo\04-clip.ps1 -What PrGreen` and `-What PrRed`.

Measured through the web UI on 2026-12-07 (12:54 to 13:15 UTC) against `http://localhost:3000`, API `http://localhost:8000`.

| Link | State on GitHub | Verdict | First WHY line (blocking reason first) | Gate wall time / `LATENCY_MS` | Source line shown | Stations |
|---|---|---|---|---|---|---|
| https://github.com/fastapi/fastapi/pull/16802 | merged, "Bump Sentry SDK to 3.0.0", diff 3.8 KiB | **GREEN** `ev_119d3385b4a5` | `lockfile_hunks_elided:1` | 4.5 s / 4,065 to 4,228 ms | `fastapi/fastapi#16802 @ f8f8283` | all six passed |
| https://github.com/fastapi/fastapi/pull/11560 | open, "Implement `OAuth2ClientCredentials` class", diff 12.3 KiB | **RED** `ev_aaa44a46000c` | `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | 4.5 s / 4,287 to 4,326 ms | `fastapi/fastapi#11560 @ e6ed103` | leak scan skipped, policy failed, others passed |
| https://github.com/fastapi/fastapi/pull/16849 | dependabot bump | not run as a link. The full diff is 275,053 bytes, over the 128 KiB gate limit: expect the API to answer `too_large` (HTTP 413). Untested live. | | | | |

Notes
- Head SHAs are whatever the PR head is on the day. For #11560 (open) the head can move. If the "Source" line differs from the table, that is GitHub changing; say what is on screen.
- The API caches a fetched PR for 5 minutes. A second fetch shows a `cached` chip, takes 0.1 to 0.2 s and makes no GitHub call. The gate still runs and still spends SIE credits.
- A new PR costs 2 unauthenticated GitHub requests (limit 60 per hour per IP, shared with everything else on this machine's IP). The video needs 4. To avoid the limit, add `GITHUB_TOKEN=<read-only token>` to `.env` and `docker compose up -d` (see `README.md`, "GitHub quota"). Without a token, check the quota with `00-preflight.ps1`; it needs at least 12 left.
- The narration for #11560 differs from run to run. In the dry run it read "The code change was blocked because it lacks an empty credential guard in the FastAPI OAuth2 security module ...". It is advisory. Python decided; the first WHY line is the reason.
- The static finding behind RED is that the fetched diff has no empty-token check. Do not claim FastAPI returns 200 for an empty bearer token; nothing here tests that.
- If GitHub is unavailable, use **Paste diff** with `demo\diffs\fastapi-16802-clean.diff` or `fastapi-11560-risky.diff`: same verdicts, no GitHub call, no "Source" line.
