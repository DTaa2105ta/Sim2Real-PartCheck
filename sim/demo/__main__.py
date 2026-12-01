"""CLI to prepare assets, build scenes and run the local ROS demo."""

import argparse
import json
import logging
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from . import assets, runtime
from .config import Common, Demo, load_yaml
from .ros_config import write_ros
from .scene import generate
from .world import write_world

log = logging.getLogger(__name__)


def build(config: Common, demo: Demo) -> None:
    """Verify the runtime inputs and write one demo and its provenance."""
    report = json.loads(config.report.read_text())
    digest = assets.sha256(config.model)
    if report["split"] != "real_dev" or report["model_sha256"] != digest:
        raise ValueError(f"{config.model}: SHA-256 does not match {config.report}")
    if list(report["class_names"].values()) != assets.names(config):
        raise ValueError("E4 report and configured class catalogs differ")

    manifest, parts = assets.catalog(config)
    placements = generate(
        parts,
        demo.part_count,
        demo.seed,
        config.placement,
        config.camera,
        config.attempts,
    )
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", config.image], text=True
    ).strip()
    output = config.workspace / demo.id
    output.mkdir(parents=True, exist_ok=True)
    write_world(output / "world.sdf", demo.id, config, placements, manifest["parts"])
    write_ros(output, config)
    snapshot = {
        "config": config.model_dump(mode="json"),
        "demo": demo.model_dump(),
        "instances": [
            {**asdict(item), "z": item.part.size[2] / 2} for item in placements
        ],
        "dataset_revision": load_yaml(config.modal_config)["iasset_revision"],
        "image_id": image_id,
        "model_sha256": digest,
        "python": sys.version.split()[0],
        "blender": manifest["blender"],
        "assets": {
            item.part.name: manifest["parts"][item.part.name] for item in placements
        },
    }
    (output / "snapshot.json").write_text(
        json.dumps(snapshot, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    runtime.validate(config, demo.id)
    log.info("Built %s with %d parts", output, len(placements))


def main() -> None:
    """Dispatch a demo operation using the selected config."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--common", type=Path, required=True)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("assets").add_argument("--blender", type=Path, required=True)
    for name in ("build", "live", "sample"):
        subcommands.add_parser(name).add_argument("demo", type=Path, nargs="+")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        config = Common.model_validate(load_yaml(args.common))
        if args.command == "assets":
            assets.prepare(config, args.blender)
            return
        for path in args.demo:
            demo = Demo.model_validate(load_yaml(path))
            build(config, demo)
            if args.command != "build":
                runtime.run(config, demo.id, live=args.command == "live")
                if args.command == "sample":
                    image = config.workspace / demo.id / "rgb.png"
                    (image.parent / "rgb.sha256").write_text(
                        f"{assets.sha256(image)}  rgb.png\n"
                    )
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        subprocess.CalledProcessError,
    ) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
