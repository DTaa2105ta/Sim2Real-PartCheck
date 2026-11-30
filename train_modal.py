"""Configure Modal workloads for the pinned I-AsSET data."""

import logging
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import modal
import yaml

from partcheck.config import ExperimentConfig, ModalConfig
from partcheck.evaluate import evaluate, write_report
from partcheck.prepare import SCENES, prepare

REPO = "moiaraya/I-AsSET"
MATERIAL = "Synthetic_Train_Sets/Additive_Ablation_Study/4k_Material_Randomized/yolo"
CAD = "Assets/CADs"
CLASSES = f"{MATERIAL}/classes.txt"
EXPECTED_COUNTS = {
    f"{MATERIAL}/images/train": 3200,
    f"{MATERIAL}/labels/train": 3200,
    f"{MATERIAL}/images/val": 800,
    f"{MATERIAL}/labels/val": 800,
    f"{CAD}/Manual": 32,
}
MOUNT = Path("/data")
RUNS_MOUNT = Path("/runs")
REMOTE_CONFIG = "/root/configs/modal.yaml"
config_path = (
    Path(__file__).parent / "configs/modal.yaml"
    if modal.is_local()
    else Path(REMOTE_CONFIG)
)
config = ModalConfig.from_yaml(config_path)
data_volume = modal.Volume.from_name(config.data_volume)
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("huggingface_hub==2.5.0", "pydantic==2.14.4", "pyyaml==6.0.4")
    .add_local_python_source("partcheck")
    .add_local_file(config_path, REMOTE_CONFIG)
)
app = modal.App("partcheck-fetch-data")
train_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install(
        "torch==2.7.1+cu126",
        "torchvision==0.22.1+cu126",
        index_url="https://download.pytorch.org/whl/cu126",
    )
    .pip_install("ultralytics==8.4.221", "pydantic==2.14.4", "pyyaml==6.0.4")
    .add_local_python_source("partcheck")
    .add_local_file(config_path, REMOTE_CONFIG)
)
runs_volume = modal.Volume.from_name(config.runs_volume, create_if_missing=True)
train_app = modal.App(
    "partcheck-train",
    image=train_image,
    volumes={
        str(MOUNT): data_volume.with_mount_options(read_only=True),
        str(RUNS_MOUNT): runs_volume,
    },
)


def _source_files(revision: str) -> dict[str, int]:
    from huggingface_hub import HfApi
    from huggingface_hub.hf_api import RepoFile

    api = HfApi()
    options = {"repo_type": "dataset", "revision": revision}
    cad_groups = api.list_repo_tree(REPO, path_in_repo=CAD, **options)
    print("CAD upstream:", ", ".join(sorted(entry.path for entry in cad_groups)))

    files = {}
    for directory, expected_count in EXPECTED_COUNTS.items():
        entries = api.list_repo_tree(
            REPO, path_in_repo=directory, recursive=True, **options
        )
        group = {item.path: item.size for item in entries if isinstance(item, RepoFile)}
        if len(group) != expected_count:
            raise ValueError(
                f"{directory}: expected {expected_count}, found {len(group)}"
            )
        if directory == f"{CAD}/Manual" and any(
            Path(path).suffix != ".blend" for path in group
        ):
            raise ValueError(f"{directory}: expected only .blend files")
        print(f"{directory}: {len(group)} files")
        files.update(group)

    classes = api.get_paths_info(REPO, [CLASSES], **options)
    if len(classes) != 1 or not isinstance(classes[0], RepoFile):
        raise ValueError(f"{CLASSES} is missing")
    files[classes[0].path] = classes[0].size
    return files


def _verify(destination: Path, files: dict[str, int]) -> None:
    for path, size in files.items():
        target = destination / path
        if not target.is_file() or target.stat().st_size != size:
            raise ValueError(f"Missing file or unexpected size: {target}")


@app.function(
    image=image,
    volumes={str(MOUNT): data_volume},
    cpu=1.0,
    memory=2048,
    timeout=45 * 60,
)
def fetch_data() -> None:
    """Download Material YOLO and manual CAD into the pinned Volume prefix."""
    from huggingface_hub import snapshot_download

    revision = config.iasset_revision
    if revision is None or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Set iasset_revision to a full Hugging Face commit SHA")
    files = _source_files(revision)
    destination = MOUNT / "partcheck" / "iasset" / revision
    if destination.exists():
        _verify(destination, files)
        print(f"Verified {len(files)} existing files at {destination}")
        return

    with TemporaryDirectory() as staging:
        snapshot_download(
            REPO,
            repo_type="dataset",
            revision=revision,
            allow_patterns=[f"{directory}/*" for directory in EXPECTED_COUNTS]
            + [CLASSES],
            local_dir=staging,
        )
        _verify(Path(staging), files)
        # Keep partial Hub downloads and the Hub cache outside the Volume.
        shutil.copytree(staging, destination, ignore=shutil.ignore_patterns(".cache"))
    data_volume.commit()
    print(f"Saved {len(files)} files at {destination}")


@app.function(
    image=image.add_local_file(
        config_path.parent / "data/classes.yaml", "/root/configs/data/classes.yaml"
    ),
    volumes={str(MOUNT): data_volume},
    cpu=1.0,
    memory=512,
    timeout=15 * 60,
)
def prepare_data() -> None:
    """Validate Volume data, write the YOLO files and commit them."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    revision = config.iasset_revision
    if revision is None or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Set iasset_revision to a full Hugging Face commit SHA")
    classes_path = config_path.parent / "data/classes.yaml"
    names = yaml.safe_load(classes_path.read_text(encoding="utf-8"))["names"]
    counts = prepare(MOUNT, revision, names)
    data_volume.commit()
    print(f"Validated image counts: {counts}")


def _stage_dataset(
    data: Path, scratch: Path, splits: tuple[str, ...] = ("train", "val")
) -> Path:
    """Keep Ultralytics label cache files on writable container storage."""
    from ultralytics.data.utils import IMG_FORMATS

    spec = yaml.safe_load(data.read_text(encoding="utf-8"))
    for split in splits:
        images = []
        for index, source in enumerate(spec[split]):
            source_images = Path(source)
            source_labels = source_images.parent.parent / "labels" / source_images.name
            group = scratch / split / str(index)
            image_link = group / "images" / source_images.name
            label_link = group / "labels" / source_images.name
            for link, target in (
                (image_link, source_images),
                (label_link, source_labels),
            ):
                link.parent.mkdir(parents=True)
                link.symlink_to(target.resolve(strict=True), target_is_directory=True)
            images.extend(
                str(image_link / image.name)
                for image in sorted(source_images.iterdir())
                if image.suffix[1:].lower() in IMG_FORMATS and image.is_file()
            )
        # Manifests preserve the aliases Ultralytics uses to derive its cache path.
        manifest = scratch / f"{split}.txt"
        manifest.write_text("\n".join(images) + "\n", encoding="utf-8")
        spec[split] = str(manifest)
    staged = scratch / data.name
    staged.write_text(yaml.safe_dump(spec), encoding="utf-8")
    return staged


@train_app.function(cpu=8.0, memory=24 * 1024, retries=1)
def train_remote(options: dict, run: str, resume: bool) -> None:
    """Train on the prepared synthetic split and persist the run."""
    from ultralytics import YOLO

    revision = config.iasset_revision
    if not revision:
        raise ValueError("Set iasset_revision in configs/modal.yaml")
    experiment = ExperimentConfig.model_validate(options)
    data = (
        MOUNT / "partcheck" / "iasset" / revision / "yolo" / f"{experiment.data}.yaml"
    )
    if not data.is_file():
        raise FileNotFoundError(f"Missing prepared data YAML: {data}. Run make data.")

    output = RUNS_MOUNT / run
    last = output / "weights" / "last.pt"
    owner = output / ".modal-call"
    call_id = modal.current_function_call_id()
    if call_id is None:
        raise RuntimeError("Training requires a Modal Function call")
    if resume and not last.is_file():
        raise FileNotFoundError(f"Missing checkpoint for resume: {last}")
    # The call ID remains the same when Modal retries its input.
    if (
        output.exists()
        and not resume
        and (not owner.is_file() or owner.read_text(encoding="utf-8") != call_id)
    ):
        raise FileExistsError(f"Run {run} already exists. Choose a new name or resume.")
    if not last.is_file() and (output / "results.csv").exists():
        raise RuntimeError(f"Run {run} has metrics but no checkpoint to resume")
    if last.is_file():
        saved = yaml.safe_load((output / "args.yaml").read_text(encoding="utf-8"))
        if Path(saved["data"]).parts[-2:] != (revision, data.name):
            raise ValueError(
                f"Run {run} was trained on a different dataset or revision"
            )
    output.mkdir(exist_ok=True)
    owner.write_text(call_id, encoding="utf-8")

    with TemporaryDirectory() as scratch:
        stage = Path(scratch) / revision
        stage.mkdir()
        staged = str(_stage_dataset(data, stage))
        if last.is_file():
            # Each attempt needs its own staged dataset, including on resume.
            YOLO(str(last)).train(resume=str(last), data=staged, device=0)
        else:
            train_args = experiment.model_dump(exclude={"name", "data", "model"})
            YOLO(experiment.model).train(
                data=staged,
                project=str(RUNS_MOUNT),
                name=run,
                exist_ok=True,
                device=0,
                **train_args,
            )
    runs_volume.commit()


@train_app.local_entrypoint()
def train_model(
    exp: str, gpu: str, timeout: int, run: str = "", resume: bool = False
) -> None:
    """Validate launch arguments before allocating a GPU."""
    simple_name = r"[A-Za-z0-9][A-Za-z0-9_-]*"
    if not re.fullmatch(simple_name, exp):
        raise ValueError("Set EXP to a simple experiment name")
    experiment = ExperimentConfig.from_yaml(config_path.parent / "exp" / f"{exp}.yaml")
    run = run or experiment.name
    if not re.fullmatch(simple_name, run):
        raise ValueError("Set RUN to a simple run name")
    if experiment.data not in {"material", "physics", "combined"}:
        raise ValueError("Training requires a prepared synthetic dataset")
    if gpu not in {"L4", "T4"} or not 0 < timeout <= 24 * 3600:
        raise ValueError("Set GPU to L4 or T4 and TIMEOUT to seconds within 24 hours")
    train_remote.with_options(gpu=gpu, timeout=timeout).remote(
        experiment.model_dump(), run, resume
    )


eval_app = modal.App("partcheck-evaluate")
eval_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install(
        "torch==2.7.1+cpu",
        "torchvision==0.22.1+cpu",
        index_url="https://download.pytorch.org/whl/cpu",
    )
    .pip_install(
        "ultralytics==8.4.221",
        "onnxruntime==1.24.4",
        "pydantic==2.14.4",
        "pyyaml==6.0.4",
    )
    .add_local_python_source("partcheck")
    .add_local_file(config_path, REMOTE_CONFIG)
)


@eval_app.function(
    image=eval_image,
    volumes={
        str(MOUNT): data_volume.with_mount_options(read_only=True),
        str(RUNS_MOUNT): runs_volume.with_mount_options(read_only=True),
    },
    cpu=8.0,
    memory=8192,
    timeout=15 * 60,
)
def evaluate_remote(model: str, dataset: str, imgsz: int) -> bytes:
    """Run the same evaluator on Modal and return the report to the caller."""
    revision = config.iasset_revision
    if not revision:
        raise ValueError("Set iasset_revision in configs/modal.yaml")
    model_path = Path(model)
    if not model_path.is_file():
        raise FileNotFoundError(f"Missing model: {model_path}")
    if imgsz == 0:
        args = model_path.parents[1] / "args.yaml"
        imgsz = yaml.safe_load(args.read_text(encoding="utf-8"))["imgsz"]
    data = MOUNT / "partcheck" / "iasset" / revision / "yolo" / f"{dataset}.yaml"
    with TemporaryDirectory() as scratch:
        data = _stage_dataset(data, Path(scratch), ("val",))
        report = Path(scratch) / "report.json"
        evaluate(model_path, data, imgsz, report, revision, device="cpu")
        return report.read_bytes()


@eval_app.local_entrypoint()
def eval_model(
    exp: str, split: str, model_format: str, model: str = "", imgsz: int = 0
) -> None:
    """Resolve make eval arguments and save the returned JSON locally."""
    if not all(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name) for name in (exp, split)
    ):
        raise ValueError("Set EXP and SPLIT to simple names")
    if model_format not in {"pt", "onnx"}:
        raise ValueError("Set FORMAT to pt or onnx")
    if model and (not Path(model).is_absolute() or imgsz <= 0):
        raise ValueError("MODEL requires an absolute Modal path and a positive IMGSZ")
    if imgsz < 0:
        raise ValueError("Set IMGSZ to a positive image size")
    model = model or str(RUNS_MOUNT / exp / "weights" / f"best.{model_format}")
    if Path(model).suffix != f".{model_format}":
        raise ValueError("MODEL extension must match FORMAT")
    dataset = next((scene for scene in SCENES if split == f"scene_{scene[:2]}"), split)
    contents = evaluate_remote.remote(model, dataset, imgsz)
    logging.basicConfig(level=logging.INFO)
    write_report(Path("results") / exp / f"{split}_{model_format}.json", contents)
