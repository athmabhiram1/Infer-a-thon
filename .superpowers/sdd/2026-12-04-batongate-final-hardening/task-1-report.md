# Task 1 report: Disable unverified remediation upgrades

## Result
Remediation now returns a structured YELLOW / human-review result whenever it cannot apply and verify a real candidate. The literal passing placeholder test and unused TODO plan path were removed. The API promotes remediation to GREEN only when a callback supplies all required evidence: an applied candidate, non-placeholder test path, `pytest_rc == 0`, and a successful full gate re-check. The demo's coverage beat now reports the parked-for-review behavior; the static #11560 wording is unchanged.

## Verification
- Regression tests: `3 passed` (unverified callback rejection, complete evidence acceptance, no-placeholder remediation result).
- Focused API/remediation suites: `20 passed`.
- Full suite: `171 passed, 1 skipped`.

## Limitation
The checked-out environment has no target repository/patch application contract or `SIE_API_KEY`. Therefore the implementation intentionally cannot produce a candidate or claim live remediation verification; it remains YELLOW for human review.

## Fix round 1: reject self-attested evidence
The API no longer upgrades remediation callbacks to GREEN. Its current runtime has no independent candidate-application, non-placeholder test provenance, or full re-gate verifier, so even a callback that self-asserts every expected field remains YELLOW. Removed the positive test that accepted fabricated proof and added the self-attested callback to the rejection regression.

### Red/green test output
Before the API change:
```text
F                                                                        [100%]
__________ test_build_verdict_rejects_unverified_remediation_results __________
E           AssertionError: assert 'GREEN' == 'YELLOW'
1 failed in 1.32s
```

After the API change:
```text
py -3.11 -m pytest tests/test_api.py tests/test_remediate.py -q
...................                                                      [100%]
19 passed in 0.96s
```
