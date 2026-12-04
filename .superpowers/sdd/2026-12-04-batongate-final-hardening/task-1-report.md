# Task 1 report: Disable unverified remediation upgrades

## Result
Remediation returns a structured YELLOW / human-review result whenever it cannot apply and verify a real candidate. The literal passing placeholder test and unused TODO plan path were removed. No callback can promote remediation to GREEN until the runtime has an independent verifier for a real applied candidate, a non-placeholder passing test, and a successful full gate re-check. The demo's coverage beat now reports the parked-for-review behavior; the static #11560 wording is unchanged.

## Verification
- Regression before the API change: failed as expected because the self-attested callback returned GREEN (`1 failed in 1.32s`).
- After the API change, `py -3.11 -m pytest tests/test_api.py tests/test_remediate.py -q`: `19 passed in 0.96s`.
- Full suite: not rerun after fix round 1.

## Limitation
No live remediation run has occurred; the separate SIE encode and reranker smokes do not verify candidate application or a full re-gate. No target repository/patch application contract or independent candidate-apply/full-re-gate verifier exists, so remediation remains fail-closed at YELLOW for human review.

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

## Report correction
The opening result summary was corrected to state the same fail-closed behavior as fix round 1: callback-supplied fields alone cannot promote a remediation result to GREEN. No code or test files changed in this correction.
