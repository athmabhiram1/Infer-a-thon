# Readiness Fix Report

## Implementation

- `/gate` now requires a valid startup-bound receipt and returns RED/503 before routing or SIE work when it is absent, stale, malformed, or for a different configured role/model set.
- `/healthz.loaded` reflects that same receipt. `scripts/prewarm.py` removes an old receipt, waits for every configured local prewarm role, atomically writes the receipt, then confirms the API accepts it. `make up` fails when that confirmation fails.
- The receipt proves only `embed` (`BAAI/bge-m3`) and `rerank_cheap_alt` (`Qwen/Qwen3-Reranker-0.6B`). It does not prove the active guard, PII extractor, or 4B reranker are loaded. Those remain unavailable under the current local CPU profile, so a valid receipt does not guarantee a successful `/gate` inference.
- Docker Compose shares `./logs` with the API container. No live SIE call or Docker service startup was performed.

## Test-first evidence

Before implementation, `py -3.11 -m pytest tests/test_readiness.py -q` failed all 3 new readiness tests as expected: missing and stale receipts still reached a 200 response, while a valid receipt was not reflected by `/healthz`.

After implementation:

```text
py -3.11 -m pytest tests/test_readiness.py tests/test_prewarm.py tests/test_api.py tests/test_api_hardening.py -q
53 passed in 1.58s

py -3.11 -m pytest -q
252 passed, 1 skipped in 19.30s

py -3.11 -m compileall -q src tests scripts
passed (exit 0)

py -3.12 -m compileall -q src tests scripts
passed (exit 0)

docker compose config -q
passed (exit 0; configuration only, no service startup)

git diff --check
passed (exit 0)
```

```text
git diff --check origin/main...HEAD
passed (exit 0; no output)
```

The whitespace-only cleanup is in commit `282a3b2cefb7c628a7211d266a968c7c72d94020`.
