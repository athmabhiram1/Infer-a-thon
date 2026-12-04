# SRE webhook replay set

These are synthetic, checked-in fixtures. They model a deleted admission webhook backend and nearby edge cases; they do not describe a live Kubernetes cluster.

- `webhook_deleted.json` records the demo case and expected RED finding.
- `traps.jsonl` contains 27 deterministic cases covering backend readiness, failure policy, certificate validity, namespace exclusions, virtual review resources, malformed inventory, and EndpointSlice joins.
- Replay with `python -m pytest tests/test_sre_traps.py -q`.

The fixtures contain no cluster credentials and the analyzer performs no Kubernetes API calls or mutations. The API's dry-run actions are proposals only.
