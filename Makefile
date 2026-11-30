UV ?= uv
PYTHON ?= 3.11
VENV_PYTHON := .venv/bin/python

.PHONY: setup check fetch-data data train eval

setup:
	$(UV) sync --locked --python $(PYTHON)

check:
	$(VENV_PYTHON) -m ruff check .
	$(VENV_PYTHON) -m ruff format --check .
	@status=0; $(VENV_PYTHON) -m pytest || status=$$?; \
		if [ "$$status" -eq 5 ]; then exit 0; fi; \
		exit "$$status"

fetch-data:
	$(UV) run --locked --with modal==1.6.4 modal run train_modal.py::fetch_data

data:
	$(UV) run --locked --with modal==1.6.4 modal run train_modal.py::prepare_data

train: check
	$(UV) run --locked --with modal==1.6.4 modal run train_modal.py::train_model \
		--exp "$(EXP)" --gpu "$(GPU)" --timeout "$(TIMEOUT)" --run "$(RUN)" \
		$(if $(filter 1,$(RESUME)),--resume)

eval:
	$(UV) run --locked --with modal==1.6.4 modal run train_modal.py::eval_model \
		--exp "$(EXP)" --split "$(SPLIT)" --model-format "$(FORMAT)" \
		--model "$(MODEL)" --imgsz "$(or $(IMGSZ),0)"
