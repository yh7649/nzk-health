PYTHON_INTERPRETER ?= .venv/bin/python
export NZK_HEALTH_HOME ?= $(CURDIR)

# Optional overrides:
#   OUTPUT_DIR=<path>    where `make build` writes the APHIAM health baseline
#   OVERWRITE=1          download the KOSIS tables again instead of reusing them

.PHONY: help install build format lint test check clean

help:
	@awk 'BEGIN {FS = ":.*?## "} /^##@/ {printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} \
		/^[a-zA-Z-]+:.*?## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

##@ Quick start: put KOSIS_API_KEY in .env, then `make install build`

install:  ## Create the venv and install the package with dev extras
	python3 -m venv .venv
	.venv/bin/pip install -e ".[dev]"

build:  ## Download what is missing and write the APHIAM health baseline
	$(PYTHON_INTERPRETER) -m nzk_health.run.cli build \
		$(if $(OUTPUT_DIR),--output-dir "$(OUTPUT_DIR)",) $(if $(OVERWRITE),--overwrite,)

##@ Maintenance

format:  ## Apply the formatter and fix import order
	$(PYTHON_INTERPRETER) -m ruff check --select I --fix src tests
	$(PYTHON_INTERPRETER) -m ruff format src tests

lint:  ## Check formatting and lint
	$(PYTHON_INTERPRETER) -m ruff format --check src tests
	$(PYTHON_INTERPRETER) -m ruff check src tests

test:  ## Run the test suite
	$(PYTHON_INTERPRETER) -m pytest -q

check: format lint test  ## Everything that must pass before a commit

clean:  ## Remove caches and build artifacts (never data/)
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
