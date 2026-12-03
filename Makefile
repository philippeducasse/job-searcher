SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
PY := $(BACKEND)/.venv/bin/python
MANAGE := $(PY) $(BACKEND)/manage.py

.DEFAULT_GOAL := run
.PHONY: run setup install backend-install frontend-install migrate seed dev backend frontend \
        scrape verify test build lint clean help

help: ## Show available targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

run: setup dev ## Install everything if needed, then start backend + frontend

setup: install migrate seed ## Install deps, migrate, load companies (first run also scrapes)

install: backend-install frontend-install ## Install Python and Node dependencies

backend-install: $(BACKEND)/.venv/.installed
$(BACKEND)/.venv/.installed: $(BACKEND)/requirements.txt
	test -d $(BACKEND)/.venv || python3 -m venv $(BACKEND)/.venv
	$(BACKEND)/.venv/bin/pip install -q -r $(BACKEND)/requirements.txt
	touch $@

frontend-install: $(FRONTEND)/node_modules/.installed
$(FRONTEND)/node_modules/.installed: $(FRONTEND)/package.json
	cd $(FRONTEND) && npm install --no-fund --no-audit
	touch $@

migrate: backend-install ## Apply database migrations
	$(MANAGE) migrate --noinput -v0

seed: migrate ## Load the company list and run a first scrape (only if the DB has no companies)
	@if [ "$$($(MANAGE) shell -v0 -c 'from jobs.models import Company; print(Company.objects.count())' 2>/dev/null | tail -1)" = "0" ]; then \
		echo "Loading companies and running the first scrape..."; \
		$(MANAGE) loaddata companies && $(MANAGE) scrape_jobs; \
	fi

dev: ## Start Django (:8000) and Vite (:5173) together; Ctrl-C stops both
	@./scripts/dev.sh

backend: ## Start only the Django server
	$(MANAGE) runserver 8000

frontend: ## Start only the Vite dev server
	cd $(FRONTEND) && npm run dev

scrape: ## Scrape all active company boards now
	$(MANAGE) scrape_jobs -v2

verify: ## Check that every company board responds
	$(MANAGE) verify_companies

test: ## Run backend tests, frontend type-check/build and lint
	$(MANAGE) test jobs
	cd $(FRONTEND) && npm run build && npm run lint

build: ## Production build of the frontend
	cd $(FRONTEND) && npm run build

clean: ## Remove venv, node_modules, build output (keeps the database)
	rm -rf $(BACKEND)/.venv $(FRONTEND)/node_modules $(FRONTEND)/dist
