include $(wildcard .env)
export

.PHONY: setup db-up db-down seed seed-catalog import-sample psql web

setup:          ## create venv and install deps
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

db-up:          ## start Postgres in Docker
	docker compose up -d db

db-down:
	docker compose down

seed:           ## rebuild schema, load catalog + SAMPLE price history
	.venv/bin/python db/seed.py

seed-catalog:   ## rebuild schema, catalog only (no sample prices)
	.venv/bin/python db/seed.py --no-prices

import-sample:  ## import the SAMPLE retailer feeds as today's prices
	.venv/bin/python ingest/import_feed.py --retailer Backcountry data/sample_feeds/sample_backcountry.csv
	.venv/bin/python ingest/import_feed.py --retailer CampSaver data/sample_feeds/sample_campsaver.csv

psql:
	psql "$(DATABASE_URL)"

web:            ## serve the prototype at http://localhost:8000
	cd web && python3 -m http.server 8000
