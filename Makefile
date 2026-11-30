UV ?= uv
PYTHON ?= 3.11
VENV_PYTHON := .venv/bin/python
YOLO_ROS_SOURCE := https://github.com/mgonzs13/yolo_ros.git\#3fa2c094b6671fa07965415973dc62c6832ff9b1
SIM_CONTAINER ?= partcheck-sim
SIM_MODEL_MOUNT = --mount "type=bind,src=$$(realpath -- "$(SIM_MODEL)"),dst=/models/best.onnx,readonly"
ifdef DISPLAY
SIM_X11 := --env DISPLAY --mount type=bind,src=/tmp/.X11-unix,dst=/tmp/.X11-unix,readonly
endif
MODAL_RUN = $(UV) run --locked --with modal==1.6.4 modal run
TRAIN_RUN = $(MODAL_RUN) train_modal.py::train_model \
	--exp "$(EXP)" --gpu "$(GPU)" --timeout "$(TIMEOUT)"

.PHONY: setup check fetch-data data train eval pipeline yolo-image yolo-image-check sim-image sim help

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
	docker run --rm --init --name "$(SIM_CONTAINER)" $(SIM_X11) \
		--env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST \
		--mount "type=bind,src=$(CURDIR)/sim,dst=/work/sim,readonly" \
		$(if $(SIM_MODEL),$(SIM_MODEL_MOUNT)) \
		partcheck-sim:jazzy bash -ec 'source /root/ros2_ws/install/setup.bash && \
		exec ros2 launch /work/sim/sim.launch.py detect:=$(if $(SIM_MODEL),true,false)'

help:
	@printf '%s\n' \
		'setup                                 Install locked dependencies' \
		'check                                 Run lint, format checks, and tests' \
		'fetch-data                            Fetch the pinned dataset into Modal' \
		'data                                  Validate data and prepare split YAML files' \
		'train EXP= GPU= TIMEOUT=              Check and train on Modal (optional RUN=, RESUME=1)' \
		'eval EXP= SPLIT= FORMAT=              Evaluate a model and write its JSON report' \
		'pipeline EXP= GPU= TIMEOUT=           Run through real_dev eval (smoke defaults: T4, 900s)' \
		'yolo-image                            Build the pinned yolo_ros image' \
		'yolo-image-check                      Check the yolo_ros executable and ONNX Runtime link' \
		'sim-image                             Add Gazebo, ros_gz and RViz to the verified image' \
		'sim [SIM_MODEL=]                      Start RGB-D sim and optionally run YOLO with a local ONNX file' \
		'help                                  List available targets'
