UV ?= uv
PYTHON ?= 3.11
VENV_PYTHON := .venv/bin/python

.PHONY: setup check

setup:
	$(UV) sync --locked --python $(PYTHON)

check:
	$(VENV_PYTHON) -m ruff check .
	$(VENV_PYTHON) -m ruff format --check .
	@status=0; $(VENV_PYTHON) -m pytest || status=$$?; \
		if [ "$$status" -eq 5 ]; then exit 0; fi; \
		exit "$$status"
