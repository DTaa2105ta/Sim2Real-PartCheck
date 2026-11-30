UV ?= uv
PYTHON ?= 3.11
VENV_PYTHON := .venv/bin/python
MODAL_RUN = $(UV) run --locked --with modal==1.6.4 modal run
TRAIN_RUN = $(MODAL_RUN) train_modal.py::train_model \
	--exp "$(EXP)" --gpu "$(GPU)" --timeout "$(TIMEOUT)"

.PHONY: setup check fetch-data data train eval pipeline help

setup:
	$(UV) sync --locked --python $(PYTHON)

check:
	$(VENV_PYTHON) -m ruff check .
	$(VENV_PYTHON) -m ruff format --check .
	@status=0; $(VENV_PYTHON) -m pytest || status=$$?; \
		if [ "$$status" -eq 5 ]; then exit 0; fi; \
		exit "$$status"

fetch-data:
	$(MODAL_RUN) train_modal.py::fetch_data

data:
	$(MODAL_RUN) train_modal.py::prepare_data

train: check
	$(TRAIN_RUN) --run "$(RUN)" $(if $(filter 1,$(RESUME)),--resume)

eval:
	$(MODAL_RUN) train_modal.py::eval_model \
		--exp "$(EXP)" --split "$(SPLIT)" --model-format "$(FORMAT)" \
		--model "$(MODEL)" --imgsz "$(or $(IMGSZ),0)"

ifeq ($(EXP),smoke)
pipeline: GPU ?= T4
pipeline: TIMEOUT ?= 900
endif
pipeline: check
	$(MAKE) data
	$(TRAIN_RUN) --run "$(EXP)"
	$(MAKE) eval EXP="$(EXP)" SPLIT=real_dev FORMAT=pt MODEL= IMGSZ=

help:
	@printf '%s\n' \
		'setup                                 Install locked dependencies' \
		'check                                 Run lint, format checks, and tests' \
		'fetch-data                            Fetch the pinned dataset into Modal' \
		'data                                  Validate data and prepare split YAML files' \
		'train EXP= GPU= TIMEOUT=              Check and train on Modal (optional RUN=, RESUME=1)' \
		'eval EXP= SPLIT= FORMAT=              Evaluate a model and write its JSON report' \
		'pipeline EXP= GPU= TIMEOUT=           Run through real_dev eval (smoke defaults: T4, 900s)' \
		'help                                  List available targets'
