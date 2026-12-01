"""Import the pinned CAD catalog and verify exported mesh bounds."""

import json
import logging
import shutil
import subprocess
import sys
from hashlib import file_digest
from math import inf, isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import Common, load_yaml
from .scene import Part

BLENDER_VERSION = "4.5.17"
log = logging.getLogger(__name__)


def sha256(path: Path) -> str:
    """Hash an input or generated asset."""
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def names(config: Common) -> list[str]:
    """Use the E4 class list as the CAD catalog."""
    return load_yaml(config.classes)["names"]


def eligible_names(config: Common) -> list[str]:
    """Select the demo catalog without changing the model's class indices."""
    classes = names(config)
    excluded = set(config.exclude_parts)
    if unknown := excluded - set(classes):
        raise ValueError(f"Unknown excluded CAD classes: {sorted(unknown)}")
    return [name for name in classes if name not in excluded]


def bounds(path: Path) -> tuple[list[float], list[float]]:
    """Read exporter vertices to cross-check the Blender bounds in meters."""
    lower, upper = [inf] * 3, [-inf] * 3
    with path.open() as stream:
        for line in stream:
            if line.startswith("v "):
                for axis, value in enumerate(map(float, line.split()[1:4])):
                    lower[axis] = min(lower[axis], value)
                    upper[axis] = max(upper[axis], value)
    if not all(
        isfinite(lo) and isfinite(hi) and hi > lo
        for lo, hi in zip(lower, upper, strict=True)
    ):
        raise ValueError(f"{path}: expected nonempty mesh with positive dimensions")
    return lower, upper


def prepare(config: Common, blender: Path) -> None:
    """Export every source to an isolated directory and write the verified manifest."""
    version = subprocess.check_output([blender, "--version"], text=True).splitlines()[0]
    if version.split()[:2] != ["Blender", BLENDER_VERSION]:
        raise ValueError(f"Expected Blender {BLENDER_VERSION}, got {version}")
    root = config.workspace / "meshes"
    root.mkdir(parents=True, exist_ok=True)
    manifest = {}
    errors = []
    for name in eligible_names(config):
        source = config.workspace / "cad" / f"{name}.blend"
        try:
            manifest[name] = _export(root, name, source, blender)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            errors.append(f"{name}: {error}")
    if errors:
        raise ValueError("\n".join(errors))
    (root / "manifest.json").write_text(
        json.dumps({"blender": version, "parts": manifest}, indent=2, sort_keys=True)
        + "\n"
    )


def _export(root: Path, name: str, source: Path, blender: Path) -> dict:
    if not source.is_file():
        raise ValueError(f"Missing {source}")
    source_hash = sha256(source)
    destination = root / name
    metadata = destination / "asset.json"
    if metadata.exists():
        prior = json.loads(metadata.read_text())
        if (
            prior["source"] == source_hash
            and prior.get("exporter")
            == sha256(Path(__file__).with_name("export_blender.py"))
            and all(
                sha256(destination / file) == digest
                for file, digest in prior["files"].items()
            )
        ):
            return prior
    log.info("Exporting %s", source)
    with TemporaryDirectory(dir=root) as temporary:
        work = Path(temporary).resolve()
        obj = work / f"{name}.obj"
        subprocess.run(
            [
                blender,
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                source.resolve(),
                "--python-exit-code",
                "1",
                "--python",
                Path(__file__).with_name("export_blender.py").resolve(),
                "--",
                obj,
            ],
            check=True,
        )
        measured = json.loads(obj.with_suffix(".json").read_text())
        lower, upper = bounds(obj)
        # OBJ coordinates round to six decimal places.
        if not all(
            isclose(expected, exported, abs_tol=1e-6)
            for expected_axis, exported_axis in zip(
                measured, (lower, upper), strict=True
            )
            for expected, exported in zip(expected_axis, exported_axis, strict=True)
        ):
            raise ValueError("OBJ bounds differ from the evaluated Blender bounds")
        material = obj.with_suffix(".mtl")
        for line in material.read_text().splitlines():
            if (
                line.startswith(("map_", "norm "))
                and not (work / line.split()[-1]).is_file()
            ):
                raise ValueError(f"Missing exported texture: {line}")
        obj.with_suffix(".json").unlink()
        record = {
            "source": source_hash,
            "exporter": sha256(Path(__file__).with_name("export_blender.py")),
            "size": [hi - lo for lo, hi in zip(lower, upper, strict=True)],
            "offset": [-(lo + hi) / 2 for lo, hi in zip(lower, upper, strict=True)],
            "files": {
                str(file.relative_to(work)): sha256(file)
                for file in sorted(work.rglob("*"))
                if file.is_file()
            },
        }
        destination.mkdir(exist_ok=True)
        shutil.copytree(work, destination, dirs_exist_ok=True)
        metadata.write_text(json.dumps(record, sort_keys=True))
        return record


def catalog(config: Common) -> tuple[dict, list[Part]]:
    """Load the exported manifest and validate that all inputs are intact."""
    root = config.workspace / "meshes"
    manifest = json.loads((root / "manifest.json").read_text())
    required = eligible_names(config)
    if missing := set(required) - manifest["parts"].keys():
        raise ValueError(
            f"Missing demo assets: {sorted(missing)}; run make demo-assets"
        )
    records = {name: manifest["parts"][name] for name in required}
    manifest["parts"] = records
    for name, record in records.items():
        for file, digest in record["files"].items():
            if sha256(root / name / file) != digest:
                raise ValueError(f"CAD checksum mismatch: {name}/{file}")
    log.info("Verified %d meshes using Python %s", len(records), sys.version.split()[0])
    return manifest, [
        Part(name, tuple(record["size"])) for name, record in records.items()
    ]
