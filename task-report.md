# SIE live demo task report

## Paths
- `scripts/sie_live_demo.py`: fixed-candidate live `score()` command, rules.yaml model loader, score validation/ranking, safe metadata allowlist, credential redaction.
- `tests/test_sie_live_demo.py`: offline tests for the SDK call shape, score ordering/validation, metadata filtering, and API-key redaction.
- `Makefile`: `sie-demo` target.
- `README.md`: model/task/code-path map and active-gate versus demo/configured-only distinction.
- `docs/DEMO-SCRIPT.md`: isolated live proof beat and explicit recording/capture instruction.

## TDD and verification
- RED: `py -3.11 -m pytest tests/test_sie_live_demo.py -q` failed during collection because `scripts.sie_live_demo` did not exist.
- GREEN: same command passed: 3 passed.
- `git diff --check`: passed.
- Tests made no SIE network calls.

## Limitation
- The live `make sie-demo` command was not run; it requires a configured `SIE_API_KEY` and live SIE endpoint. This does not prove a full `/gate` run or that a video was recorded.

## Standards review round 1: `cost_usd` metadata
- RED: `py -3.11 -m pytest tests/test_sie_live_demo.py -q` — 1 failed, 2 passed. The failure showed `request.cost_usd` was emitted despite the expected sanitized result.
- GREEN: after removing `cost_usd` from `REQUEST_FIELDS`, `py -3.11 -m pytest tests/test_sie_live_demo.py -q` — 3 passed.
- `git diff --check` — passed (only Git line-ending conversion warnings).
- Retained `request.id` as request provenance metadata; it is not used to imply billing or cost.
