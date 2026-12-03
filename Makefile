.PHONY: up demo verify evidence down freeze

up:
	docker compose up -d --wait
	curl --retry 30 --retry-delay 5 --fail http://localhost:8080/healthz
	python scripts/prewarm.py

demo:
	python scripts/demo.py

verify:
	python scripts/verify_chain.py ledger/audit.jsonl
	python scripts/check_evidence.py evidence/evidence.json
	python scripts/verify_metering.py logs/ledger.jsonl
	python eval/eval_lane1.py

evidence:
	python scripts/build_evidence.py --worm ledger/audit.jsonl --out evidence/evidence.json

freeze:
	python src/freezer/freeze.py --out freezer/manifest.json

down:
	docker compose down
