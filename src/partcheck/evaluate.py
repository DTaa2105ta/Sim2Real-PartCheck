"""Validate a detection model and write a reproducible JSON report."""

import argparse
import json
import logging
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import yaml

from partcheck.config import ModalConfig

LOGGER = logging.getLogger(__name__)


def write_report(out: Path, contents: bytes) -> None:
    """Publish a complete report at its final path."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=out.parent, delete=False) as temp:
        temp.write(contents)
    Path(temp.name).replace(out)
    LOGGER.info("Saved evaluation report to %s", out)


def evaluate(
    model: Path,
    data: Path,
    imgsz: int,
    out: Path,
    dataset_revision: str,
    *,
    device: str = "cpu",
    plots: Path | None = None,
) -> None:
    """Run Ultralytics validation and write its detection metrics."""
    from ultralytics import YOLO, __version__

    model, data = model.resolve(strict=True), data.resolve(strict=True)
    if model.suffix not in {".pt", ".onnx"} or not model.is_file():
        raise ValueError(f"Expected a .pt or .onnx model file: {model}")
    if imgsz <= 0 or not dataset_revision:
        raise ValueError("Evaluation requires a positive imgsz and a dataset revision")

    names = yaml.safe_load(data.read_text(encoding="utf-8"))["names"]
    entries = enumerate(names) if isinstance(names, list) else names.items()
    names = {int(class_id): name for class_id, name in entries}
    with model.open("rb") as file:
        model_sha256 = file_digest(file, "sha256").hexdigest()
    started_at = datetime.now(UTC).isoformat()
    detector = YOLO(str(model), task="detect")
    if detector.names != names:
        raise ValueError("The model class names and IDs must match the data YAML")

    with TemporaryDirectory() as scratch:
        metrics = detector.val(
            data=str(data),
            imgsz=imgsz,
            device=device,
            batch=1,
            plots=plots is not None,
            project=str(Path(plots or scratch).resolve()),
            name=out.stem,
        )
    ap = dict(zip(metrics.box.ap_class_index, metrics.box.ap, strict=True))
    report = {
        "split": data.stem,
        "data": data.name,
        "dataset_revision": dataset_revision,
        "model": model.name,
        "model_sha256": model_sha256,
        "ultralytics_version": __version__,
        "started_at": started_at,
        "imgsz": imgsz,
        "device": device,
        "batch": 1,
        "map50": float(metrics.box.map50),
        "map50_95": float(metrics.box.map),
        "class_names": names,
        "ap_per_class": {
            class_id: float(ap[class_id]) if class_id in ap else None
            for class_id in names
        },
        "speed": {stage: float(ms) for stage, ms in metrics.speed.items()},
    }
    contents = json.dumps(report, indent=2, allow_nan=False) + "\n"
    write_report(out, contents.encode("utf-8"))


def main() -> None:
    """Run evaluation from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--imgsz", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path("configs/modal.yaml"))
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--plots", type=Path)
    args = parser.parse_args()
    config = ModalConfig.from_yaml(args.config)
    if not config.iasset_revision:
        raise ValueError(f"Set iasset_revision in {args.config}")
    logging.basicConfig(level=logging.INFO)
    evaluate(
        args.model,
        args.data,
        args.imgsz,
        args.out,
        config.iasset_revision,
        device=args.device,
        plots=args.plots,
    )


if __name__ == "__main__":
    main()
