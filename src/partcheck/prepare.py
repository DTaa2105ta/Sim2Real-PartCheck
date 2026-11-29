"""Validate the pinned I-AsSET splits and prepare YOLO dataset YAMLs."""

import logging
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from os import scandir
from os.path import relpath
from pathlib import Path
from typing import TypeVar

import yaml

IMAGE_SUFFIXES = {".jpeg", ".jpg", ".png"}
CLASS_COUNT = 32
SCENES = {
    "01_control_lighting": 101,
    "02_sunlight_window": 67,
    "03_floor_backgrounds": 100,
    "04_robot_scene": 240,
}
LOGGER = logging.getLogger(__name__)
T = TypeVar("T")


def _read_files(read: Callable[[Path], T], paths: Iterable[Path]) -> list[T]:
    # Opening many individual files on a Volume is latency-bound.
    pool = ThreadPoolExecutor()
    try:
        return list(pool.map(read, paths))
    finally:
        pool.shutdown(cancel_futures=True)


def _validate_label(label: Path) -> None:
    for number, row in enumerate(label.read_text(encoding="utf-8").splitlines(), 1):
        if not row.strip():
            continue
        location = f"{label}:{number}"
        try:
            class_id, *box = row.split()
            class_id = int(class_id)
            x, y, width, height = map(float, box)
        except ValueError as error:
            raise ValueError(f"{location}: invalid YOLO detection row") from error
        if not 0 <= class_id < CLASS_COUNT:
            raise ValueError(f"{location}: class ID {class_id} outside 0–31")
        if not all(0 <= value <= 1 for value in (x, y, width, height)):
            raise ValueError(f"{location}: box coordinates outside [0, 1]")


def _index_files(directory: Path, suffixes: set[str]) -> dict[str, Path]:
    files = {}
    with scandir(directory) as entries:
        for entry in sorted(entries, key=lambda entry: entry.name):
            path = Path(entry.path)
            if path.suffix.lower() in suffixes and entry.is_file():
                if path.stem in files:
                    raise ValueError(
                        f"Duplicate file stem: {files[path.stem]} and {path}"
                    )
                files[path.stem] = path
    return files


def load_pairs(images: Path, labels: Path, expected: int) -> list[tuple[Path, Path]]:
    """Match image and label files and validate each YOLO detection row."""
    image_files = _index_files(images, IMAGE_SUFFIXES)
    label_files = _index_files(labels, {".txt"})
    for paths, other, missing in (
        (image_files, label_files, "label"),
        (label_files, image_files, "image"),
    ):
        difference = paths.keys() - other.keys()
        if difference:
            raise ValueError(f"Missing {missing} for {paths[min(difference)]}")
    count = len(image_files)
    if count != expected:
        raise ValueError(f"{images}: expected {expected} images, found {count}")
    _read_files(_validate_label, label_files.values())
    LOGGER.info("Validated %s image-label pairs in %s", count, images)
    return [(image, label_files[stem]) for stem, image in image_files.items()]


def _digest(image: Path) -> bytes:
    with image.open("rb") as file:
        return file_digest(file, "sha256").digest()


def check_disjoint(left: list[Path], right: list[Path]) -> None:
    """Reject byte-identical images shared between splits, even under other names."""
    LOGGER.info("Checking overlap between %s and %s images", len(left), len(right))
    hashes = dict(zip(_read_files(_digest, left), left, strict=True))
    for digest, image in zip(_read_files(_digest, right), right, strict=True):
        duplicate = hashes.get(digest)
        if duplicate is not None:
            raise ValueError(f"Image shared between splits: {duplicate} and {image}")


def _link(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_symlink() and not target.exists():
        target.symlink_to(relpath(source, target.parent))
    if not target.is_symlink() or not target.samefile(source):
        raise ValueError(f"Expected {target} to link to {source}")


def prepare(root: Path, revision: str, names: list[str]) -> dict[str, int]:
    """Validate source splits and create missing YOLO YAMLs and real symlinks."""
    if len(names) != CLASS_COUNT:
        raise ValueError(f"Expected {CLASS_COUNT} class names")
    raw = root / "iris_raw"
    pinned = root / "partcheck" / "iasset" / revision
    output = pinned / "yolo"
    sets = "Synthetic_Train_Sets"
    material = pinned / sets / "Additive_Ablation_Study" / "4k_Material_Randomized"
    physics = raw / sets / "4K_Physics_Intrinsics_RGB_Exp"
    datasets = {}
    images = {"train": [], "val": []}
    for name, group, train_count in (
        ("material", material, 3200),
        ("physics", physics, 3199),
    ):
        source = group / "yolo"
        datasets[name] = {}
        for split, count in (("train", train_count), ("val", 800)):
            directory = source / "images" / split
            pairs = load_pairs(directory, source / "labels" / split, count)
            images[split].extend(image for image, _ in pairs)
            datasets[name][split] = [str(directory)]
    check_disjoint(images["train"], images["val"])
    datasets["combined"] = {
        split: datasets["material"][split] + datasets["physics"][split]
        for split in images
    }

    real = raw / "Real_Test_Set"
    scenes = {
        scene: load_pairs(
            real / "images/by_scene" / scene / "rgb",
            real / "annotations/yolo/by_scene" / scene,
            count,
        )
        for scene, count in SCENES.items()
    }
    dev, *test = scenes
    check_disjoint(
        [image for image, _ in scenes[dev]],
        [image for scene in test for image, _ in scenes[scene]],
    )
    real_view = output / "real"
    real_splits = {scene: [scene] for scene in scenes}
    real_splits.update(real_dev=[dev], real_test=test, real_full=list(scenes))
    for name, group in real_splits.items():
        datasets[name] = {
            "train": None,
            "val": [str(real_view / "images" / scene) for scene in group],
        }

    output.mkdir(parents=True, exist_ok=True)
    for scene, pairs in scenes.items():
        for image, label in pairs:
            _link(image, real_view / "images" / scene / image.name)
            _link(label, real_view / "labels" / scene / label.name)
    for name, splits in datasets.items():
        path = output / f"{name}.yaml"
        contents = yaml.safe_dump({**splits, "names": names}, sort_keys=False)
        if not path.exists():
            with path.open("x", encoding="utf-8") as file:
                file.write(contents)
        elif path.read_text(encoding="utf-8") != contents:
            raise ValueError(f"Existing YAML differs from validated split: {path}")
    counts = {split: len(files) for split, files in images.items()}
    counts.update(
        {
            name: sum(len(scenes[scene]) for scene in group)
            for name, group in real_splits.items()
        }
    )
    return counts
