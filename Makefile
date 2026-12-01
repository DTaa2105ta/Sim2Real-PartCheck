UV ?= uv
PYTHON ?= 3.11
VENV_PYTHON := .venv/bin/python
YOLO_ROS_SOURCE := https://github.com/mgonzs13/yolo_ros.git\#3fa2c094b6671fa07965415973dc62c6832ff9b1
SIM_CONTAINER ?= partcheck-sim
SIM_WORLD ?= $(if $(LAYOUT),layout$(LAYOUT),layout00)
SIM_EVAL_TIMEOUT ?= 60
SIM_MODEL_MOUNT = --mount "type=bind,src=$$(realpath -- "$(SIM_MODEL)"),dst=/models/best.onnx,readonly"
ifdef DISPLAY
SIM_X11 := --env DISPLAY --mount type=bind,src=/tmp/.X11-unix,dst=/tmp/.X11-unix,readonly
endif
MODAL_RUN = $(UV) run --locked --with modal==1.6.4 modal run
API_PORT ?= 8000
API_WAIT_TIMEOUT ?= 60
SMOKE_URL ?= http://127.0.0.1:$(API_PORT)
SMOKE_VERSION ?= $(EXP)
export EXP TAG API_PORT SMOKE_URL SMOKE_VERSION SIM_WORLD DATA FORMAT

define validate_api_tag
case "$(1)" in \
	'') printf '%s\n' 'Missing argument. Usage: $(2)' >&2; exit 1;; \
	[!A-Za-z0-9]*|*[!A-Za-z0-9_-]*) printf '%s\n' 'Invalid name. Use letters, digits, hyphens or underscores, starting with a letter or digit. Usage: $(2)' >&2; exit 1;; \
esac
endef

export define VERIFY_API_REPORT
import hashlib, json, sys
from pathlib import Path

root = Path(sys.argv[1])
report = json.loads((root / "report.json").read_bytes())
with (root / "best.onnx").open("rb") as model:
    digest = hashlib.file_digest(model, "sha256").hexdigest()
if report.get("split") != "real_dev" or report.get("model_sha256") != digest:
    sys.exit("Expected a real_dev report with SHA-256 matching best.onnx")
endef

TRAIN_RUN = $(MODAL_RUN) train_modal.py::train_model \
	--exp "$(EXP)" --gpu "$(GPU)" --timeout "$(TIMEOUT)"

.PHONY: setup check fetch-data data train eval eval-plots pipeline yolo-image yolo-image-check sim-image sim help
.PHONY: export deploy smoke rollback sim-eval

setup:
	$(UV) sync --locked --python $(PYTHON)

check:
	$(VENV_PYTHON) -m ruff check .
	$(VENV_PYTHON) -m ruff format --check .
	@status=0; env -u SMOKE_URL -u SMOKE_VERSION $(VENV_PYTHON) -m pytest || status=$$?; \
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

eval-plots: FORMAT ?= pt
eval-plots:
	@set -eu; $(call validate_api_tag,$$EXP,make eval-plots EXP=e3 DATA=<local-split.yaml>); \
		test -f "$$DATA" || { printf 'Expected a local split YAML in DATA: %s\n' "$$DATA" >&2; exit 1; }; \
		case "$$FORMAT" in pt|onnx) ;; *) printf 'Expected FORMAT=pt or FORMAT=onnx\n' >&2; exit 1;; esac; \
		run="data/$$EXP"; \
		imgsz=$$($(VENV_PYTHON) -c 'from pathlib import Path; import sys, yaml; print(yaml.safe_load(Path(sys.argv[1]).read_text())["imgsz"])' "$$run/args.yaml"); \
		split=$$(basename "$$DATA" .yaml); \
		YOLO_AUTOINSTALL=False $(UV) run --locked --group serve python -m partcheck.evaluate \
			--model "$$run/best.$$FORMAT" --data "$$DATA" --imgsz "$$imgsz" \
			--out "$$run/plots/$${split}_$$FORMAT.json" --plots "$$run/plots"

ifeq ($(EXP),smoke)
pipeline: GPU ?= T4
pipeline: TIMEOUT ?= 900
endif
pipeline: check
	$(MAKE) data
	$(TRAIN_RUN) --run "$(EXP)"
	$(MAKE) eval EXP="$(EXP)" SPLIT=real_dev FORMAT=pt MODEL= IMGSZ=

export:
	@set -eu; $(call validate_api_tag,$$EXP,make export EXP=e3); \
		run="data/$$EXP"; \
		test -f "$$run/best.pt" || { printf 'Missing checkpoint: %s/best.pt\n' "$$run" >&2; exit 1; }; \
		test ! -e "$$run/best.onnx" || { printf 'ONNX already exists: %s/best.onnx\n' "$$run" >&2; exit 1; }; \
		imgsz=$$($(VENV_PYTHON) -c 'from pathlib import Path; import sys, yaml; print(yaml.safe_load(Path(sys.argv[1]).read_text())["imgsz"])' "$$run/args.yaml"); \
		YOLO_AUTOINSTALL=False $(UV) run --locked --group serve yolo export \
			model="$$run/best.pt" format=onnx imgsz="$$imgsz" device=cpu opset=12 simplify=False

deploy: check
	@set -eu; $(call validate_api_tag,$$EXP,make deploy EXP=e3); \
		context=$$(mktemp -d); trap 'rm -rf "$$context"' EXIT; \
		cp "results/$$EXP/real_dev_onnx.json" "$$context/report.json"; \
		cp "data/$$EXP/best.onnx" "$$context/best.onnx"; \
		$(VENV_PYTHON) -c "$$VERIFY_API_REPORT" "$$context"; \
		mkdir -p "$$context/src/partcheck"; \
		cp Dockerfile pyproject.toml uv.lock "$$context"; \
		cp src/partcheck/*.py "$$context/src/partcheck/"; \
		image="partcheck-api:$$EXP"; \
		release=$$(cd "$$context" && sha256sum Dockerfile pyproject.toml uv.lock best.onnx report.json src/partcheck/*.py | sha256sum); \
		if current=$$(docker image inspect --format '{{index .Config.Labels "partcheck.release"}}' "$$image" 2>/dev/null); then \
			test "$$current" = "$$release" || { printf 'Refusing to replace existing image tag %s\n' "$$image" >&2; exit 1; }; \
		else docker build -t "$$image" --label "partcheck.release=$$release" --build-arg MODEL_VERSION="$$EXP" "$$context"; fi
	$(MAKE) rollback TAG="$$EXP"
	$(MAKE) smoke SMOKE_URL="http://127.0.0.1:$$API_PORT" SMOKE_VERSION="$$EXP"

smoke:
	@test -n "$$SMOKE_URL" && test -n "$$SMOKE_VERSION" || { printf '%s\n' 'Set SMOKE_URL and SMOKE_VERSION (or EXP)' >&2; exit 1; }
	$(VENV_PYTHON) -m pytest tests/test_api.py::test_smoke

rollback:
	@set -eu; $(call validate_api_tag,$$TAG,make rollback TAG=e1); \
		image="partcheck-api:$$TAG"; \
		docker image inspect "$$image" >/dev/null; \
		API_IMAGE="$$image" docker compose up --no-build --pull never --wait --wait-timeout "$(API_WAIT_TIMEOUT)"

yolo-image:
	docker build --progress=plain --platform linux/amd64 --build-arg ROS_DISTRO=jazzy \
		--target deps -t yolo_ros:t11-deps '$(YOLO_ROS_SOURCE)'
	docker build --progress=plain --platform linux/amd64 --target yolo -t yolo_ros:jazzy - < Dockerfile.sim

yolo-image-check:
	docker run --rm yolo_ros:jazzy bash -ec '\
		source /root/ros2_ws/install/setup.bash && \
		prefix=$$(ros2 pkg prefix yolo_ros) && printf "yolo_ros: %s\n" "$$prefix" && \
		ros2 pkg executables yolo_ros | grep -Fx "yolo_ros yolo_node" && \
		ldd "$$prefix/lib/libyolo_ros_core.so" | grep -F "libonnxruntime.so.1 => /"'

sim-image: yolo-image-check
	docker build --progress=plain --platform linux/amd64 --target sim -t partcheck-sim:jazzy - < Dockerfile.sim

sim:
	@test -f "sim/worlds/$$SIM_WORLD.sdf" || { printf 'World not found: %s\n' "$$SIM_WORLD" >&2; exit 1; }
	docker run --rm --init --name "$(SIM_CONTAINER)" $(if $(filter 1,$(SIM_DETACH)),--detach,$(SIM_X11)) \
		--env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST \
		--env GZ_SIM_RESOURCE_PATH=/work/sim/models --env SIM_WORLD \
		--mount "type=bind,src=$(CURDIR)/sim,dst=/work/sim,readonly" \
		$(if $(SIM_MODEL),$(SIM_MODEL_MOUNT)) \
		partcheck-sim:jazzy bash -ec 'source /root/ros2_ws/install/setup.bash && \
		exec ros2 launch /work/sim/sim.launch.py world:="$$SIM_WORLD" detect:=$(if $(SIM_MODEL),true,false)'

sim-eval:
	@set -eu; \
		test -f "$(SIM_MODEL)" || { printf '%s\n' 'Usage: make sim-eval SIM_MODEL=data/e4/best.onnx' >&2; exit 1; }; \
		digest=$$(sha256sum -- "$(SIM_MODEL)"); \
		mkdir -p data/t19 results/sim; \
		for world in sim/worlds/*.sdf; do ( \
			name=$$(basename "$$world" .sdf); \
			printf 'Evaluating %s\n' "$$name"; \
			container=$$($(MAKE) --no-print-directory -s sim SIM_WORLD="$$name" SIM_CONTAINER="$(SIM_CONTAINER)-eval" SIM_DETACH=1); \
			trap 'docker stop --signal SIGINT "$$container" >/dev/null' EXIT; \
			timeout "$(SIM_EVAL_TIMEOUT)" bash -c 'until docker logs "$$1" 2>&1 | grep -Fq "First inference completed"; do sleep 1; done' bash "$$container" \
				|| { docker logs "$$container" >&2; printf 'YOLO inference did not start for %s\n' "$$name" >&2; exit 1; }; \
			docker exec "$$container" bash -ec 'source /root/ros2_ws/install/setup.bash; \
				exec ros2 topic echo --once --full-length --timeout "$$1" /yolo/cam0/detections_3d yolo_msgs/msg/DetectionArray' \
				bash "$(SIM_EVAL_TIMEOUT)" > "data/t19/$$name.yaml"; \
			$(VENV_PYTHON) sim/eval_sim.py "$$world" "data/t19/$$name.yaml" --model-sha256 "$${digest%% *}" > "data/t19/$$name.json"; \
			mv "data/t19/$$name.json" "results/sim/$$name.json"; \
		); done

help:
	@printf '%s\n' \
		'setup                                 Install locked dependencies' \
		'check                                 Run lint, format checks, and tests' \
		'fetch-data                            Fetch the pinned dataset into Modal' \
		'data                                  Validate data and prepare split YAML files' \
		'train EXP= GPU= TIMEOUT=              Check and train on Modal (optional RUN=, RESUME=1)' \
		'eval EXP= SPLIT= FORMAT=              Evaluate a model and write its JSON report' \
		'eval-plots EXP= DATA= [FORMAT=pt]     Generate local validation plots using a split YAML' \
		'pipeline EXP= GPU= TIMEOUT=           Run through real_dev eval (smoke defaults: T4, 900s)' \
		'export EXP=                          Export data/<exp>/best.pt on CPU using saved args.yaml' \
		'deploy EXP=                          Check, build, start and smoke the API image' \
		'smoke SMOKE_VERSION= [SMOKE_URL=]    Test the live API over HTTP' \
		'rollback TAG=                        Start an existing local API image' \
		'yolo-image                            Build the pinned yolo_ros image' \
		'yolo-image-check                      Check the yolo_ros executable and ONNX Runtime link' \
		'sim-image                             Add Gazebo, ros_gz and RViz to the verified image' \
		'sim [LAYOUT=00] [SIM_MODEL=]          Start RGB-D sim (SIM_WORLD also supported)' \
		'sim-eval SIM_MODEL=                   Measure XY in every Gazebo world' \
		'help                                  List available targets'

DEMO_CONFIG_DIR ?= sim/config/demos
DEMO_BLENDER ?= data/demo/tools/blender-4.5.17-linux-x64/blender
DEMO_CLI = $(VENV_PYTHON) -m sim.demo --common "$(DEMO_CONFIG_DIR)/common.yaml"

.PHONY: demo-assets demo-build demo-samples demo
demo-assets:
	$(DEMO_CLI) assets --blender "$(DEMO_BLENDER)"

demo-build:
	$(DEMO_CLI) build "$(DEMO_CONFIG_DIR)/$(DEMO).yaml"

demo-samples:
	$(DEMO_CLI) sample "$(DEMO_CONFIG_DIR)"/demo_*.yaml

demo:
	$(DEMO_CLI) live "$(DEMO_CONFIG_DIR)/$(DEMO).yaml"
