.PHONY: help dev lint lint-fix type-check test bench

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

dev:  ## Run the API with reload
	uvicorn main:app --reload --port 8100

lint:  ## Check formatting + lint
	ruff format --check . && ruff check .

lint-fix:  ## Autofix formatting + lint
	ruff format . && ruff check --fix .

type-check:  ## mypy
	mypy app/ config/

test:  ## pytest
	pytest tests/ -v

bench:  ## Compare asyncio vs crawlee fetch runtimes
	python scripts/benchmark_runtimes.py
