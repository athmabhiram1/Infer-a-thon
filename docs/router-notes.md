# Router notes (W2b: diff-aware routing)

## Problem fixed
`route_query` received the raw unified diff as if it were a Python file, hit `SyntaxError`, found no
call graph and returned `quarantine/unknown-graph` for every diff. main.py then mapped every
non-blocked diff to YELLOW. Quarantine now means a concrete reason, never "we failed to parse".

## Parser: `src/gate/diffparse.py`
`parse_diff(text) -> DiffParse(files, errors)`. Never raises. Handles `diff --git`, `---/+++` (with
timestamps), `/dev/null`, add/modify/delete/rename (+similarity), `Binary files ... differ`,
`GIT binary patch`, `\ No newline at end of file`, CRLF, default hunk lengths, blank context lines
stripped by tools. Hunk bodies are consumed by the `@@` line counts, so `--- x` inside a hunk is
content. Errors are `code:detail` strings (`hunk_truncated`, `bad_hunk_header`, `hunk_without_file`,
`no_file_headers`, `empty_diff`, `nul_byte_in_diff`, `combined_diff_unsupported`, ...).
Spec: GNU diffutils manual, Unified Format.

## Route table (diff input)
| Condition | route | reasons |
|---|---|---|
| parse errors / no files | quarantine | `diff_unparseable:<err>` |
| > 1 MiB chars or > 300 files | quarantine | `diff_too_large:...` |
| binary file outside docs/lockfile | quarantine | `binary_file_changed:<path>` |
| added .py file fails `ast.parse` | quarantine | `python_unparseable:<path>` |
| requirements/pyproject line with index URL, git+, http | quarantine | `manifest_source_redirect:<path>` |
| auth/security path (security, auth, token, oauth, secret, crypto, jwt, password, credential, ...) | quarantine | `auth_surface_changed` (+`auth_changed_without_tests`) |
| CI/build config (.github, ci/, Dockerfile, compose, ...) | quarantine | `ci_config_changed` |
| source changed, no test file in diff | quarantine | `source_changed_without_tests` |
| only tests / docs / lockfiles / dependency-only manifest | fast | `tests_only`, `docs_only`, `lockfile_only`, `manifest_only`, or `low_risk_paths_only` + `touches_<cat>` |
| source + tests in same diff | allow (advisory SIE rerank; served + margin < threshold => quarantine `rerank_margin_low`) | `source_with_tests` |

Auth uses route `quarantine` on purpose: main.py (unchanged) only recognises `quarantine`; any other
route can be GREEN. Until main.py adopts `reasons`, auth PRs are YELLOW at best. `pyproject.toml` is a
manifest only when every changed line looks like a dependency/version line; otherwise it is source.

## New plan fields
`RoutePlan(RouteDecision)` in router.py (schemas.py untouched) adds `reasons: list[str]` and
`tests_to_run: list[str]`. `tests_to_run` = test files touched in the diff + name-convention
mapping (`fastapi/security/oauth2.py` -> `tests/test_security_oauth2*.py`, `__init__.py` in security
-> `tests/test_security_*.py`, else `tests/test_<stem>*.py`); globs resolve to real files when an
`inventory` of pytest node IDs is passed.

## Non-diff input
Python source dicts still use the original AST blast-radius path (`_route_files_legacy`), now wrapped
with reasons (`ast_blast_radius_known`, `unknown_blast_radius`, `input_not_diff_or_python:<path>`).
Text that is neither a diff nor Python is quarantined with that last reason.

## Behaviour changes to old tests
No pre-existing router test needed editing (no `tests/test_router*.py` existed before; test_gate.py,
test_sie_adapter.py and test_api_hardening.py pass unchanged). Golden labels untouched.
