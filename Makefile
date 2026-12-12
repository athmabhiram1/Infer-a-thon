.PHONY: up logs ps prewarm demo sie-demo verify verify-sample seed evidence down freeze

up:
	docker compose up -d --build --wait
	curl --retry 30 --retry-delay 5 --fail http://localhost:8000/healthz
logs:
	docker compose logs -f --tail=100 api
ps:
	docker compose ps
prewarm:
	python scripts/prewarm.py

demo:
	python scripts/demo.py

sie-demo:
	python scripts/sie_live_demo.py

verify:
	python src/freezer/freeze.py --verify freezer/manifest.json --require-complete
	python scripts/verify_chain.py ledger/audit.jsonl
	python scripts/build_evidence.py --verify evidence/evidence.json
	python scripts/check_evidence.py evidence/
	python scripts/verify_metering.py ledger/audit.jsonl
	python eval/eval_lane1.py --no-write
	python -m pytest -q

verify-sample:
	@echo SAMPLE data: fixtures/seed/ is a committed offline sample, not production evidence
	python scripts/verify_chain.py fixtures/seed/audit.sample.jsonl
	python scripts/build_evidence.py --verify fixtures/seed/evidence.sample.json
	python scripts/check_evidence.py fixtures/seed/evidence.sample.json
	python scripts/verify_metering.py fixtures/seed/audit.sample.jsonl
seed:
	python scripts/build_seed.py
evidence:
	python scripts/build_evidence.py --run-id $${RUN_ID:-live} --from-sources --worm ledger/audit.jsonl --out evidence/evidence.json

freeze:
	python src/freezer/freeze.py --out freezer/manifest.json

down:
	docker compose down
