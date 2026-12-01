"""Check the demo sampler with small offline geometry fixtures."""

from itertools import combinations
from math import pi

import pytest

from sim.demo.config import Camera, Demo
from sim.demo.scene import Part, Placement, fits, generate, overlaps

CAMERA = Camera(
    xyz=(0, 0, 0.45),
    rpy=(0, pi / 2, pi / 2),
    width=960,
    height=720,
    hfov=1,
    rate=10,
    near=0.05,
    far=3,
)
REGION = (0.38, 0.28)
PARTS = [Part(f"part_{index}", (0.035, 0.024, 0.015)) for index in range(32)]


def test_layout_is_deterministic_and_bounded():
    """The full count is deterministic, distinct and geometrically valid."""
    first = generate(PARTS, 30, 1, REGION, CAMERA, 1000)
    assert first == generate(PARTS[::-1], 30, 1, REGION, CAMERA, 1000)
    assert first != generate(PARTS, 30, 2, REGION, CAMERA, 1000)
    assert len(first) == len({item.part.name for item in first}) == 30
    assert all(fits(item, REGION, CAMERA) for item in first)
    assert not any(overlaps(a, b) for a, b in combinations(first, 2))


def test_invalid_geometry():
    """Reject overlap, edge crossings and a region too small for the mesh."""
    first = Placement(PARTS[0], 0, 0, 0)
    assert overlaps(first, Placement(PARTS[1], 0.005, 0, 0.4))
    assert not fits(Placement(PARTS[1], REGION[0] / 2, 0, 0.4), REGION, CAMERA)
    with pytest.raises(ValueError, match="placed 0/1"):
        generate(PARTS, 1, 1, (0.01, 0.01), CAMERA, 3)


def test_invalid_count_and_demo_id():
    """Reject missing catalog entries and unsafe demo names."""
    with pytest.raises(ValueError, match="unique classes"):
        generate(PARTS[:2], 3, 1, REGION, CAMERA, 10)
    with pytest.raises(ValueError, match="id"):
        Demo(id="../other", seed=1, part_count=30)
