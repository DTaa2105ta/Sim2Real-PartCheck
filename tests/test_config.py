from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from partcheck.config import ExperimentConfig, ModalConfig

CONFIGS = Path(__file__).resolve().parents[1] / "configs"


def test_smoke_config() -> None:
    config = ExperimentConfig.from_yaml(CONFIGS / "exp/smoke.yaml")
    assert config.name == "smoke"
    assert config.epochs == 1
    assert config.fraction == 0.05


def test_modal_config() -> None:
    config = ModalConfig.from_yaml(CONFIGS / "modal.yaml")
    assert config.data_volume == "kitvision-data"
    assert config.runs_volume == "partcheck-runs"


@pytest.mark.parametrize(
    "schema, filename, field, value, error_type",
    [
        (ExperimentConfig, "exp/e1.yaml", "epohs", 50, "extra_forbidden"),
        (ExperimentConfig, "exp/e1.yaml", "epochs", "50", "int_type"),
        (ExperimentConfig, "exp/e1.yaml", "epochs", None, "missing"),
        (ModalConfig, "modal.yaml", "volume", "kitvision-data", "extra_forbidden"),
        (ModalConfig, "modal.yaml", "iasset_revision", 123, "string_type"),
        (ModalConfig, "modal.yaml", "runs_volume", None, "missing"),
    ],
)
def test_invalid_config(
    schema: type[ExperimentConfig | ModalConfig],
    filename: str,
    field: str,
    value: int | str | None,
    error_type: str,
    tmp_path: Path,
) -> None:
    payload = yaml.safe_load((CONFIGS / filename).read_text(encoding="utf-8"))
    if error_type == "missing":
        del payload[field]
    else:
        payload[field] = value
    path = tmp_path / "invalid.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")

    with pytest.raises(ValidationError) as raised:
        schema.from_yaml(path)

    (error,) = raised.value.errors()
    assert error["loc"] == (field,)
    assert error["type"] == error_type


def test_ablation_configs_only_vary_by_name_and_data() -> None:
    shared = []
    for name, data in (("e1", "material"), ("e2", "physics"), ("e3", "combined")):
        path = CONFIGS / "exp" / f"{name}.yaml"
        config = ExperimentConfig.from_yaml(path)
        assert config.name == path.stem
        assert config.data == data
        assert config.fraction == 1.0
        shared.append(config.model_dump(exclude={"name", "data"}))

    assert shared[0] == shared[1] == shared[2]
