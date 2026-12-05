# W2c report (docs and compliance)

Files: README.md, THIRD-PARTY-NOTICES.md, docs/RUBRIC-MAP.md, docs/DEMO-SCRIPT.md, docs/SUBMISSION.md (new), BUILD_STATUS.md. TODO.md does not exist; .gitignore needed no change (`docs/context7-log.md` and `/logs/` already ignored).

Claims corrected in README: removed `targets/fastapi/` (now `fixtures/prs/` + manifest); leak scan moved from `freeze_leak.py` cosine claim to `src/freezer/leak.py` (bge-m3), marked not wired into `/gate`; dropped `docs/context7-log.md`; Python 3.12; Docker on Serverless with `local-sie` profile, port 8000; SIE table rebuilt with call, file, on-path flag and live status from lane reports; added "What is real vs simulated"; eval numbers quoted from evals/prs/report.json (2026-12-05T18:25:36Z); removed "thresholds calibrated against corpus" claim.

Wiring check (main.py, last read at the end of this task): `sie_leak/sie_narrate/sie_decide` and `leak_fn/narrate_fn/decide_fn` exist in uncommitted W2a edits, but nothing passes them from `/gate` yet. README says "not called from /gate in this checkout". Re-check after W2a lands.

Licenses: all 15 requirements packages listed. Re-verified via PyPI JSON this run: sie-sdk 0.11.6 (Apache-2.0), lancedb (Apache classifier). Others keep the earlier 2026-12-03 verification; not re-fetched. Transitive deps not audited (stated in the file).

Problem-statement Google Doc: fetch returned only a sign-in stub. Opening kept; TODO in docs/SUBMISSION.md.
