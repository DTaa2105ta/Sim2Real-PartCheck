"""Measure XY localization from one ROS detection message and a world SDF."""

import argparse
import json
from math import dist, isfinite
from pathlib import Path
from statistics import median
from xml.etree import ElementTree

import yaml


def _ground_truth(world: ElementTree.Element) -> dict[str, tuple[float, float]]:
    parts = {}
    for include in world.findall("include"):
        if include.findtext("name") == "table":
            continue
        uri = include.findtext("uri", "")
        if not uri.startswith("model://") or uri == "model://":
            raise ValueError(f"Expected a model:// URI, got {uri!r}")
        name = uri.removeprefix("model://")
        if name in parts:
            raise ValueError(f"Expected one object per class in the world: {name}")
        pose = include.find("pose")
        if pose is None or pose.get("relative_to"):
            raise ValueError(f"Expected a world-relative pose for {name}")
        x, y, *_ = (pose.text or "").split()
        parts[name] = float(x), float(y)
    return parts


def main() -> None:
    """Write one sim-to-sim XY report to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("detections", type=Path)
    parser.add_argument("--model-sha256")
    args = parser.parse_args()
    world = ElementTree.parse(args.world).find("world")
    if world is None:
        raise ValueError(f"Missing <world> in {args.world}")
    parts = _ground_truth(world)
    (message,) = (
        doc
        for doc in yaml.safe_load_all(args.detections.read_text())
        if doc is not None
    )
    if not isinstance(message, dict) or not isinstance(message.get("detections"), list):
        raise TypeError(f"Expected a ROS detection array in {args.detections}")
    detections = message["detections"]

    best = {}
    for detection in detections:
        name = detection["class_name"]
        if not isfinite(detection["score"]):
            raise ValueError(f"Expected a finite score for {name}")
        if name in parts and (
            name not in best or detection["score"] > best[name]["score"]
        ):
            best[name] = detection

    objects = []
    errors = []
    for name, expected in parts.items():
        measured = error = score = None
        if name in best:
            box = best[name]["bbox3d"]
            if box["frame_id"] != "table":
                raise ValueError(
                    f"Expected frame table for {name}, got {box['frame_id']!r}"
                )
            position = box["center"]["position"]
            measured = position["x"], position["y"]
            score = best[name]["score"]
            error = dist(expected, measured) * 1000
            errors.append(error)
        objects.append(
            {
                "class_name": name,
                "sdf_xy_m": expected,
                "detected_xy_m": measured,
                "score": score,
                "xy_error_mm": error,
            }
        )

    report = {
        "evaluation": "sim-to-sim",
        "axes": ["x", "y"],
        "frame": "table",
        "world": world.attrib["name"],
        "model_sha256": args.model_sha256,
        "expected": len(parts),
        "found": len(best),
        "detection_rate": len(best) / len(parts) if parts else None,
        "median_xy_error_mm": median(errors) if errors else None,
        "max_xy_error_mm": max(errors, default=None),
        "false_positives": len(detections) - len(best),
        "objects": objects,
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
