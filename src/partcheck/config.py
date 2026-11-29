"""Load and validate experiment and Modal configuration."""

from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError


class _YamlConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @classmethod
    def from_yaml(cls, path: Path) -> Self:
        """Read a YAML file and validate it against this schema."""
        try:
            return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (yaml.YAMLError, ValidationError) as error:
            error.add_note(f"Config file: {path}")
            raise


class ExperimentConfig(_YamlConfig):
    """Parameters for a single training experiment."""

    name: str
    data: str
    model: str
    imgsz: int
    batch: int
    epochs: int
    patience: int
    optimizer: str
    lr0: float
    seed: int
    fraction: float = 1.0


class ModalConfig(_YamlConfig):
    """Volume names and the I-AsSET dataset revision."""

    data_volume: str
    runs_volume: str
    iasset_revision: str | None
