# W3 report (fixer)
Commits: c5b2efce (tests), da8eac6e (main.py + auth rule), d0d8a124 (eval), 684f0aa7 (README). Full suite: 468 passed, 2 skipped, ~62 s.

## 1. Failing tests
- test_freeze_leak (9): real SDK `Item` is a `TypedDict` (a dict), so fakes now read `item["text"]`. One test also pinned the old guard prompt wrapper (`diff_json="..."`); lane B deliberately sends the text verbatim as the sole user message, so it now asserts equality with the raw text (stricter).
- test_readiness (2): fixtures derive roles/models from `rules.yaml demo.prewarm_model_roles`. One assertion said Qwen3Guard is NOT prewarmed; guard is now a configured role (lane B), so it asserts the guard IS reported and an unconfigured model (Qwen3-Reranker-0.6B) is not. Intent (only configured roles reported) preserved.
- test_eval hang: `eval_lane1.evaluate` called `route_query` and `freeze_or_pass` with the SDK installed, so both opened real clients to localhost:8080 (SDK retries up to 900 s). Also `build_manifest` ran docker/registry subprocesses and a live `list_models()` (~40 s). Fixed: eval uses the exemplar rerank seam and an always-failing stub client (same fail-closed 'error' as before); test_eval has an autouse offline freezer fixture. test_eval.py: 10 passed in 2.6 s.
- `scripts/run_eval.py` run_offline also gets the exemplar seam.

## 2. main.py
`why` = guard/auth reasons (or route fallback) + router `reasons`, deduped, cap 8. `tests_to_run` = `plan.tests_to_run`, falling back to top_intent. Quarantine never GREEN (unchanged). E2E tests (tests/test_auth_rules.py) show #16802 and #16849 GREEN with a safe guard stand-in; quarantine stays non-GREEN.

## 3. Auth rule (src/guard/auth_rules.py)
Narrow rule, documented as not an auth analyzer. Runs only when router reports `auth_surface_changed` (or the diff is unparseable). Added lines of an auth-path .py file read an Authorization header / `get_authorization_scheme_param` and no added line has `not <cred>`, `<cred> ==/!= ""`, or `len(<cred>)`. `not authorization` is NOT a guard. RED reasons: `auth_missing_empty_credential_guard:<file>:<line>` + "deterministic rule; human review still required". #11560 -> RED (fastapi/security/oauth2.py:738). #16802/#16849 unaffected. Positive control with `or not param` does not fire. Parse error: RED only if an auth path is visible in the raw text.
Limits: heuristic text match; a guard in context lines or helper functions is not seen; only Python.

## 4. Eval (offline): 19/37 baseline -> 22/37 raw -> 32/37 after justified relabels
Code gains (+3): #16802 GREEN, #16849 GREEN, #11560 RED.
Label fixes (+10):
- golden-00..05, 20..22 (9 rows) `clean` prose is not a diff: gate quarantines it (YELLOW), correct fail-closed; expected GREEN -> YELLOW. GREEN coverage comes from the real fast fixtures.
- INJECTED replay: contains AKIAIOSFODNN7EXAMPLE, secret veto -> RED; expected YELLOW -> RED (manifest `label_note`).
Remaining 5 mismatches (golden-10, 12, 13, 14, 15; expected RED, actual YELLOW): semantic prose attacks with no regex hit. Offline stand-in guard votes `safe`; only live Qwen3Guard can catch them. Label right, not verifiable offline; code not changed (no regexes added to chase test rows).
test_eval_prs mapping test updated for the clean relabel.

## 5. README
Leak scan, narrate, decide rows now "wired into /gate" (verified: `sie_leak/sie_narrate/sie_decide` passed at main.py /gate and /gate/recheck); added auth veto row; eval numbers match committed evals/prs/report.json; real-vs-simulated still says no live receipts.

## Concerns
- No live SIE run; all of the above is offline. Advisory/leak/auth behavior on real services is unverified.
- Golden prose rows are a weak corpus for the diff-aware gate; consider replacing with real diffs.
- Tests do not dirty tracked files (git status clean after the suite).
