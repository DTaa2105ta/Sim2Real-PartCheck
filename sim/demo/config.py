"""Validate the common rig configuration and per-demo settings."""

from math import pi
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    PositiveInt,
    model_validator,
)

Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Vector = tuple[FiniteFloat, FiniteFloat, FiniteFloat]
Size = tuple[Positive, Positive, Positive]
Channel = Annotated[float, Field(ge=0, le=1)]
Color = tuple[Channel, Channel, Channel, Channel]


class Config(BaseModel):
    """Reject unknown settings and non-finite values."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Camera(Config):
    """Camera pose for the directly overhead rig, in meters."""

    xyz: Vector
    rpy: Vector
    width: PositiveInt
    height: PositiveInt
    hfov: Annotated[float, Field(gt=0, lt=3.141592653589793)]
    rate: Positive
    near: Positive
    far: Positive


class RigBox(Config):
    """One static piece of the camera support."""

    name: str
    xyz: Vector
    size: Size


class TableMaterial(Config):
    """Tabletop colors and PBR surface properties."""

    ambient: Color
    diffuse: Color
    specular: Color
    metalness: Channel
    roughness: Channel


class DirectionalLight(Config):
    """A configurable directional source with a neutral light color."""

    name: str
    direction: Vector
    intensity: Positive
    specular: Color
    cast_shadows: bool

    @model_validator(mode="after")
    def validate_direction(self) -> "DirectionalLight":
        """Reject a light with no direction."""
        if not any(self.direction):
            raise ValueError("light direction must be nonzero")
        return self


class Environment(Config):
    """Scene-wide background, ambient illumination and shadows."""

    ambient: Color
    background: Color
    shadows: bool


class Common(Config):
    """Shared scene, runtime and ROS settings."""

    classes: Path
    modal_config: Path
    cad_directory: str
    workspace: Path
    model: Path
    report: Path
    image: str
    timeout: PositiveInt
    sample_frame: PositiveInt
    table: Size
    table_material: TableMaterial
    exclude_parts: list[str] = Field(default_factory=list)
    placement: tuple[Positive, Positive]
    attempts: PositiveInt
    camera: Camera
    rig: list[RigBox]
    gui_pose: tuple[
        FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat
    ]
    environment: Environment | None = None
    lights: list[DirectionalLight] = Field(min_length=1)
    table_frame: str
    camera_frame: str
    optical_frame: str
    gz_camera: str
    rgb: str
    depth: str
    camera_info: str
    points: str
    clock: str
    yolo_namespace: str
    yolo_camera: str
    marker_lifetime: Positive
    confidence: Annotated[float, Field(ge=0, le=1)]
    iou: Annotated[float, Field(gt=0, le=1)]

    @model_validator(mode="after")
    def validate_geometry(self) -> "Common":
        """Reject a placement region outside the table or an invalid camera."""
        if any(region > table for region, table in zip(self.placement, self.table)):
            raise ValueError("placement region must fit on the table")
        if self.camera.rpy != (0, pi / 2, pi / 2):
            raise ValueError(
                "camera must face straight down with image axes aligned to the table"
            )
        if not self.camera.near < self.camera.xyz[2] < self.camera.far:
            raise ValueError("table surface must lie between the camera clip planes")
        return self


class Demo(Config):
    """Settings that vary between layouts."""

    id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    seed: int
    part_count: PositiveInt


def load_yaml(path: Path) -> dict:
    """Read a YAML mapping with the path in errors."""
    try:
        value = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(value, dict):
        raise TypeError(f"{path}: expected a YAML mapping")
    return value
