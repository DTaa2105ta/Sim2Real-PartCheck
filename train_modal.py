"""Fetch and prepare the pinned I-AsSET data on Modal."""

import logging
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import modal
import yaml

from partcheck.config import ModalConfig
from partcheck.prepare import prepare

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
