# Demo data provenance (Lane E)

All fixtures are listed in `fixtures/prs/manifest.json` (URL, fetch date, bytes, sha256).

| File | Provenance | Notes |
|---|---|---|
| `fixtures/prs/fastapi-16802-clean.diff` | UPSTREAM, fastapi/fastapi#16802 (merged) | Full diff, 3852 bytes. |
| `fixtures/prs/fastapi-11560-risky.diff` | UPSTREAM, fastapi/fastapi#11560 (open feature PR) | Full diff, 12638 bytes. "Risky" is our static label, not an upstream claim. |
| `fixtures/prs/fastapi-16849-dependabot-trimmed.diff` | UPSTREAM, fastapi/fastapi#16849 (dependabot bump), TRIMMED | Upstream is 275053 bytes (over the 128 KiB gate limit). `uv.lock` was cut at a hunk boundary (26 of 39 hunks kept). Upstream body sha256 is in the manifest. |
| `fixtures/prs/INJECTED-synthetic-fastapi-16849-replay.diff` | LOCAL SYNTHETIC | Replay of the trimmed #16849 with an INJECTED symlink entry (mode 120000) and the AWS docs example key. **Upstream #16849 contains neither.** The safe patch applier rejects it by design. |
| `fixtures/cart/` | LOCAL SYNTHETIC, real runnable Python | `project/cart.py::cart_total` plus tests; `change.diff` adds a bulk-discount branch with no test. |

Fetch method: the public `.diff` URLs, no authentication (see manifest `fetch_method`).
Expected verdicts in the manifest are labels. The offline pipeline (see `evals/prs/report.md`)
does not match all of them: raw diffs are not parsed as Python by `route_query`, so non-blocked
diffs route to quarantine and come out YELLOW; the injected diff is RED via the deterministic secret rule.

## Remediation PROPOSAL schema (`src/agent/remediate.py::remediate`)

`remediate(diff, tests_needed, sandbox_dir, rules, llm=None, *, project_dir=None, max_attempts=2) -> dict`

| key | meaning |
|---|---|
| `status` | `verified`, `failed` or `unavailable` |
| `patch_sha256` | sha256 of the diff text |
| `test_file`, `test_sha256`, `test_source` | generated pytest file (relative path, hash, text) or null |
| `pytest` | `{exit_code, passed, failed, tail}` for the full suite on patched project + new test (exit_code null on timeout/no run) |
| `coverage` | `{method, changed_function, target_lines, hit_lines}`; line trace of the new test alone |
| `model` | model id from `rules.yaml` `models.remediate`, or null |
| `metering` | `{calls: [...], credits_debited: float or null}`; null means unknown |
| `attempts`, `reason` | LLM attempts used; one-line reason |
| `verdict`, `test_path`, `pytest_rc`, `why` | legacy keys; `verdict` is never GREEN |

`verified` requires: diff applies in a copy, test passes AST safety checks, full suite exits 0
within 60 s in a scrubbed environment (no `SIE_API_KEY` or other secrets), the new test alone
passes at least one test, and it executes every added executable line of the changed function.
The LLM never decides. The result is a candidate; the gate must re-check it.
