"""Sample a static tabletop layout using oriented rectangular footprints."""

from dataclasses import dataclass
from math import cos, pi, sin, tan
from random import Random

from .config import Camera


@dataclass(frozen=True)
class Part:
    """Physical mesh dimensions sorted by X, Y and Z axes."""

    name: str
    size: tuple[float, float, float]


@dataclass(frozen=True)
class Placement:
    """One centered mesh on the tabletop."""

    part: Part
    x: float
    y: float
    yaw: float

    def corners(self) -> tuple[tuple[float, float], ...]:
        """Return the four corners of the rotated footprint."""
        width, length, _ = self.part.size
        c, s = cos(self.yaw), sin(self.yaw)
        return tuple(
            (self.x + c * x - s * y, self.y + s * x + c * y)
            for x in (-width / 2, width / 2)
            for y in (-length / 2, length / 2)
        )


def overlaps(first: Placement, second: Placement) -> bool:
    """Check for overlap using the two edge directions of each rectangle."""
    for angle in (first.yaw, first.yaw + pi / 2, second.yaw, second.yaw + pi / 2):
        c, s = cos(angle), sin(angle)
        a = [x * c + y * s for x, y in first.corners()]
        b = [x * c + y * s for x, y in second.corners()]
        if max(a) <= min(b) or max(b) <= min(a):
            return False
    return True


def fits(candidate: Placement, region: tuple[float, float], camera: Camera) -> bool:
    """Require the entire bounding footprint in the table region and frustum."""
    cx, cy, cz = camera.xyz
    distance = cz - candidate.part.size[2]
    if distance <= camera.near:
        return False
    half_width = distance * tan(camera.hfov / 2)
    half_height = half_width * camera.height / camera.width
    return all(
        abs(x) <= region[0] / 2
        and abs(y) <= region[1] / 2
        and abs(x - cx) < half_width
        and abs(y - cy) < half_height
        for x, y in candidate.corners()
    )


def generate(
    parts: list[Part],
    count: int,
    seed: int,
    region: tuple[float, float],
    camera: Camera,
    attempts: int,
) -> list[Placement]:
    """Sample unique classes and place them without overlap or physics settling."""
    catalog = sorted(parts, key=lambda part: part.name)
    if not 0 < count <= len(catalog) or len({p.name for p in catalog}) != len(catalog):
        raise ValueError(f"Cannot select {count} unique classes from the catalog")
    random = Random(seed)
    selected = random.sample(catalog, count)
    selected.sort(key=lambda part: part.size[0] * part.size[1], reverse=True)
    placed = []
    for part in selected:
        for _ in range(attempts):
            candidate = Placement(
                part,
                random.uniform(-region[0] / 2, region[0] / 2),
                random.uniform(-region[1] / 2, region[1] / 2),
                random.uniform(0, 2 * pi),
            )
            if fits(candidate, region, camera) and not any(
                overlaps(candidate, previous) for previous in placed
            ):
                placed.append(candidate)
                break
        else:
            raise ValueError(
                f"Seed {seed}: placed {len(placed)}/{count}; "
                f"no valid pose for {part.name} in {attempts} attempts"
            )
    return placed
