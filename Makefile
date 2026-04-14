PYTHON ?= python3

.PHONY: install install-dev lint test verify docker-build run smoke

install:
	$(PYTHON) -m pip install -r requirements.txt

install-dev:
	$(PYTHON) -m pip install -r requirements.txt -r requirements-dev.txt

lint:
	$(PYTHON) -m ruff check .

test:
	$(PYTHON) -m unittest discover -s tests -v

verify:
	$(PYTHON) -m compileall clinical_trial_intelligence_mcp tests scripts
	$(PYTHON) -m unittest discover -s tests -v

docker-build:
	docker build -t clinical-trial-intelligence-mcp:local .

run:
	$(PYTHON) -m clinical_trial_intelligence_mcp.server

smoke:
	$(PYTHON) scripts/smoke_test.py
