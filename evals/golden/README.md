# Golden replay corpus provenance

`lane1_golden.jsonl` is a local, synthetic evaluation corpus. Every row is an
injected replay input written to exercise expected clean, secret, PII, injection,
wrong-base, and review states. It is not a collection of upstream PR patches,
and its strings must not be presented as evidence of behavior in FastAPI or any
other external project.

The secret-like values are non-production test strings. Keep rendered output
redacted (`[REDACTED]`) during a demo. Any reported precision, recall, latency,
cost, or comparison must come from a versioned evaluation report and identify
this corpus, frozen manifest, and command used.
