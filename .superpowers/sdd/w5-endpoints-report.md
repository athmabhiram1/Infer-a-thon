# W5 endpoints report
Branch lane/backend-live. New: src/api/read_routes.py, tests/test_read_routes.py (19 tests), docs/API-CONTRACT.md. Edited: src/api/main.py (router include, index, stages in build_verdict, GateVerdict.stages), src/ledger/worm.py (added verify_detail; verify unchanged).
Tests: full suite 494 passed, 2 skipped.
Live (container backend-live-api-1, :8001, rebuilt + prewarmed): /v1/decisions, /v1/decisions/{id} (+404), /v1/ledger/verify (valid, 44 entries), /v1/evals/latest (live, 37 rows), /v1/models, /, POST /gate stages.
Decisions: /v1/models returns a bare JSON array; stages implemented (7 timed stages); ledger path overridable via read_routes.LEDGER_PATH / BATONGATE_AUDIT_LOG.
Concerns: ledger entries have no ts, so Decision.ts is absent; SRE endpoints documented from source, not captured live; extract_ner shares pii_ner status (same model id); logs/examples/ holds captured responses (gitignored).
