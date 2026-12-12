# Demo diffs

Byte-exact copies of the repo fixtures (LF line endings, sha256 identical to `fixtures/prs/manifest.json`). The file `.gitattributes` in `demo/` stops Git on Windows from rewriting them to CRLF, which would change the hash and the byte count.

Each row was gated **once** through `POST http://localhost:8001/gate` (the API port on that day; the default is now 8000) with `{"diff": <file>, "budget_cents": 20}` on 2026-12-06 (UTC times below). The raw API responses are in `measured/`. Nothing in the "measured" columns was typed from memory.

| File | What it is | Source / provenance | Expected (manifest) | Measured verdict | First reason (`why[0]`) | API latency | Evidence id |
|---|---|---|---|---|---|---|---|
| `fastapi-16802-clean.diff` | Merged FastAPI test-fix PR, no `fastapi/` source touched. 3,852 bytes. | **Upstream**: https://github.com/fastapi/fastapi/pull/16802.diff, fetched 2026-12-05 | GREEN | **GREEN** | `lockfile_hunks_elided:1` | 4,406 ms | `ev_119d3385b4a5` |
| `fastapi-11560-risky.diff` | Open PR adding `OAuth2ClientCredentials`. 12,638 bytes. "Risky" is our label. | **Upstream**: https://github.com/fastapi/fastapi/pull/11560.diff, fetched 2026-12-05 | RED | **RED** | `auth_missing_empty_credential_guard:fastapi/security/oauth2.py:738` | 4,925 ms | `ev_aaa44a46000c` |
| `fastapi-16849-dependabot-trimmed.diff` | Real dependency bump. `uv.lock` cut at a hunk boundary to fit the 128 KiB gate limit (full diff is 275,053 bytes). 103,107 bytes. | **Upstream, trimmed**: https://github.com/fastapi/fastapi/pull/16849.diff | GREEN | **GREEN** | `lockfile_hunks_elided:1` | 4,243 ms | `ev_acc662cc9a0e` |
| `INJECTED-synthetic-fastapi-16849-replay.diff` | The trimmed #16849 diff **plus an injected symlink entry and the AWS docs example key `AKIAIOSFODNN7EXAMPLE`**. Upstream contains neither. 103,865 bytes. | **SYNTHETIC / INJECTED. Say so on camera.** | RED | **RED** | `secret` | 1,442 ms | `ev_60e497680831` |
| `cart-change.diff` | Adds a bulk-discount branch to `cart_total` with no test. 684 bytes. | **Synthetic, local** (`fixtures/cart/change.diff`, renamed here) | YELLOW | **YELLOW** | `route:quarantine margin:0.00` | 14,728 ms | `ev_f090c0d10628` |

Run times (UTC): cart 11:41:41Z, #16802 11:41:45Z, #11560 11:41:50Z, #16849 11:41:55Z, INJECTED 11:41:56Z.

## Things to know before you narrate these

- **All five measured verdicts equal the manifest expectation.** No surprises on verdict. (The INJECTED label was changed from YELLOW to RED earlier in the project, after the secret veto behaved as designed. That relabel is recorded in the manifest.)
- **INJECTED never reaches SIE on the gate path.** The deterministic secret veto fires first (`deterministic_veto` failed, guard/route/policy/leak_scan `skipped`). Only the advisory narration made an SIE call. Do not use this row as an SIE proof; say "this one is blocked by plain Python before any model is asked".
- **cart-change is slow (about 15 s on 2026-12-06)** because the YELLOW path also runs the remediation sandbox after the guard. Commit 75f73f9a later cut the sandbox step to about 2 s on a canned model, but the whole gate did not get measurably shorter: on 2026-12-12 it took 13.0 to 13.3 s via the API and 14.3 to 15.0 s via the UI (remediation step 8.1 to 8.2 s). Show it as a recorded clip.
- **cart-change remediation** came back `verified`: new test `tests/test_batongate_cart_total.py`, pytest `6 passed, 0 failed` in that run (the count varies because the model writes the test fresh), proposal id `rp_0e73a4baf0b6cd92` (the id differs every run; read it from the UI). The re-check call (`POST /gate/recheck`, 2026-12-06T11:52:26Z) returned **GREEN** (`ev_9a65fa56c438`, 5,060 ms) with `why` ending `recheck: verified remediation + full gate not RED`. Raw response: `measured/cart-change.recheck.response.json`. The sandbox pytest result is the gate for the upgrade; no model decides it.
- **#16802 and #11560 through the Cockpit PR link** produce the same verdict and evidence ids as the diff files (the diff text is identical), see `../prs.md`.
- A repeat run of the same diff produces the same `evidence_id` (it is derived from the diff and the verdict). The ledger still gets a new row each time.
- `/v1/models/{id}/status` shows `unknown` for models the API has not probed since it started, even when `/v1/models` says `loaded`. Use `/v1/models` (the Models page) as the source.

## Regenerate / re-measure

Costs SIE credits (metering on 2026-12-06: 19 credits for #16802, 35 for #11560, 23 for the cart re-check, 24 for #16849; the INJECTED diff metered 10, all advisory):

```powershell
$d = [IO.File]::ReadAllText("$PWD\demo\diffs\fastapi-16802-clean.diff")
$body = [Text.Encoding]::UTF8.GetBytes((@{ diff = $d; budget_cents = 20 } | ConvertTo-Json -Compress))
Invoke-RestMethod http://localhost:8000/gate -Method Post -Body $body -ContentType 'application/json'
```
