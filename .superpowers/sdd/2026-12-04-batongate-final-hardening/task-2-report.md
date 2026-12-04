# Task 2 Report: SRE Approval Token Hardening

Status: complete

Initial implementation commit: `eb97da9` — `Harden SRE approval tokens`

## Changes

- Issued 256-bit random URL-safe bearer tokens and stored/queried only their SHA-256 digests.
- Bound approvals to evidence ID, reviewed input SHA-256, and authenticated approver ID.
- Preserved atomic single-use consumption and 120-second expiry semantics; a new token can be issued after the previous approval expires.
- Migrated old approval tables by adding binding columns. Rows without those bindings, including legacy deterministic tokens, are ignored.
- Passed the verified check input digest and authenticated reviewer through SRE issue/consume routes. Denials remain RED WORM entries and do not include bearer tokens.
- Replaced predictable-token assertions with token randomness, binding, storage, replay, expiry, re-issuance, and legacy-row coverage.

## Verification

- RED: the new approval tests failed against the prior interface with four expected `TypeError` failures because it did not accept input/reviewer bindings.
- `py -3.11 -m pytest tests/test_approval.py tests/test_sre_api.py -q` — 10 passed.
- `py -3.11 -m pytest -q` — 173 passed, 1 skipped.
- `git diff --check` — passed.

## Concern

Re-gating requires the same input content that was approved, since the approval is bound to that exact input digest. A changed payload is denied and needs a new verified SRE check and approval.


## Fix Round 1

Fix commit: `82c2cc0` ? `Require canonical approval input digests`.

- Corrected the initial implementation commit reference to `eb97da9`.
- Added a regression test for a 64-character digest containing embedded whitespace. RED was confirmed: issuance did not raise `ApprovalError`.
- Enforced exactly 64 lowercase hexadecimal characters for both issuance and consumption.
- Confirmed the expiry rule is `[issued_at, expires_at)` with `expires_at = issued_at + 120 seconds`; the existing `now >= expires_at` rejection already implements it, so no expiry code change was needed.
- `py -3.11 -m pytest tests/test_approval.py tests/test_sre_api.py -q` ? 11 passed.
- `git diff --check` ? passed.
