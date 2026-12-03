# Rubric map — every judging criterion → file:line that proves it

| Criterion | Proof |
|---|---|
| Innovation (staged SIE gate, not wrapper) | `ARCHITECTURE.md` M1-M4 + `src/gate/router.py` staged plan |
| Technical execution (runs live) | `Makefile: up/demo/verify` + `docker-compose.yml` health-gated + `scripts/prewarm.py` |
| Problem + impact (blocks secrets/risky-deps pre-merge) | `src/guard/policy.py::evaluate` fail-closed + `scripts/demo.py` 3 cases |
| Use of AI / SIE meaningful | `rules.yaml` 8 SIE IDs (encode/score/extract/guard, not single embed) |
| UX (judge absorbs in 60s) | `ui/cockpit.html` 1 table + `EVIDENCE.md` 80-line cap |
| Scalability (metered, shed under burst) | `src/ledger/worm.py` + metering headers + shed levels in `rules.yaml` |
| Originality (not cookbook copy) | `docs/context7-log.md` + per-policy thresholds + freezer manifest |
