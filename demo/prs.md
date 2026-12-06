# PR links for the Cockpit ("GitHub PR link" tab)

Paste into the Cockpit, press **Fetch PR**, then **Run gate**. The three links are also offered under "Real PRs to try".
Measured on 2026-12-06 through `POST /v1/github/pr` then `POST /gate {"pr_url": ...}` on `http://localhost:8001` (one run each).

| Link | State on GitHub | Measured verdict | `why[0]` (blocking reason first) | Gate latency | Source line shown | GitHub quota after fetch |
|---|---|---|---|---|---|---|
| https://github.com/fastapi/fastapi/pull/16802 | merged | **GREEN** | `lockfile_hunks_elided:1` | 4,398 ms | `fastapi/fastapi#16802 @ f8f8283` (head `f8f82831bb89ae55e2bf9947761a4d64705a8806`) | 58/60 |
| https://github.com/fastapi/fastapi/pull/11560 | open | **RED** | `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | 4,849 ms | `fastapi/fastapi#11560 @ e6ed103` (head `e6ed1039c8d65d1ba2a167e96cb924bdffa21731`) | 56/60 |
| https://github.com/fastapi/fastapi/pull/16849 | dependabot bump | not run live as a link (its full diff is 275,053 bytes, over the 128 KiB gate limit). Expect the API to answer `too_large` (HTTP 413) for the link. | | | | |

Notes

- Head SHAs are whatever the PR head is on the day. For #11560 (open) the head can move. If the "Source" line differs from the table, that is GitHub changing, not a bug. Re-read it on screen and say what is shown.
- #16849 as a link is **untested** (it would cost GitHub quota and is expected to fail with `too_large`). Use it only if you want to show the honest "diff larger than the gate limit" message, and test it once in your dry run.
- The API caches a PR for 5 minutes. A second fetch of the same link shows a `cached` chip and does not call GitHub again. The gate itself still runs and still spends SIE credits.
- Each fetch of a new PR costs 2 unauthenticated GitHub requests (limit 60 per hour per IP). The whole video needs 4. Check the remaining quota with `00-preflight.ps1`.
- Narration (advisory) for #11560 on 2026-12-06: "The code was rejected because it lacks a mandatory empty credential guard in the OAuth2 security module ..." It is advisory and can differ on every run. Do not read it as the verdict source. Python decided; `why[0]` is the reason.
- The static finding behind RED is the same wording as `docs/DEMO-SCRIPT.md`: the fetched diff has no empty-token check. Do not claim FastAPI returns 200 for an empty bearer token; nothing here tests that.
