.PHONY: up load dbt dbt-test train stats network report test all
PYTHON ?= python
up:
	docker compose up -d
load:
	$(PYTHON) ingestion/load_to_postgres.py
dbt:
	cd pr_risk_dbt && dbt run
dbt-test:
	cd pr_risk_dbt && dbt test && dbt docs generate
train:
	cd ml && $(PYTHON) train_model.py
stats:
	cd ml && $(PYTHON) analysis_stats.py
network:
	cd network_analysis && $(PYTHON) build_network.py
report:
	$(PYTHON) scripts/render_results.py
test:
	$(PYTHON) -m pytest -q
all: dbt dbt-test train stats network report
