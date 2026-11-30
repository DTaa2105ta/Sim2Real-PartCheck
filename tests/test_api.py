import io
import json
from os import getenv
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from partcheck.api import (
    Detection,
    DetectionResponse,
    ModelInfo,
    create_app,
    get_predictor,
)


@pytest.fixture
def png_bytes():
    with io.BytesIO() as buffer:
        Image.new("RGB", (20, 20)).save(buffer, format="PNG")
        return buffer.getvalue()


@pytest.fixture
def api(tmp_path):
    report_path = tmp_path / "report.json"
    metrics = {"split": "real_dev", "map50": 0.8, "map50_95": 0.6}
    report_path.write_text(
        json.dumps({**metrics, "dataset_revision": "rev-1", "imgsz": 640})
    )
    predictor = Mock()
    loader = Mock(
        return_value=Mock(side_effect=AssertionError("Use the override in tests"))
    )
    app = create_app(
        env={
            "PARTCHECK_MODEL_PATH": "test.onnx",
            "PARTCHECK_MODEL_VERSION": "test-v1",
            "PARTCHECK_REPORT_PATH": str(report_path),
        },
        loader=loader,
    )
    app.dependency_overrides[get_predictor] = lambda: predictor
    with TestClient(app) as client:
        yield client, predictor
    loader.assert_called_once_with(Path("test.onnx"), 640)


@pytest.mark.parametrize(
    ("form", "conf"),
    [({}, 0.25), ({"conf": "0"}, 0.0), ({"conf": "0.5"}, 0.5), ({"conf": "1"}, 1.0)],
)
def test_detect_returns_original_pixel_box(api, png_bytes, form, conf):
    client, predictor = api
    predictor.return_value = [
        Detection(
            class_id=2, class_name="part", confidence=0.9, bbox_xyxy=(2, 3, 12, 15)
        )
    ]
    response = client.post(
        "/v1/detect", files={"image": ("part.png", png_bytes, "image/png")}, data=form
    )

    assert response.status_code == 200
    body = response.json()
    latency = body.pop("latency_ms")
    assert isinstance(latency, (int, float)) and latency >= 0
    assert body == {
        "model_version": "test-v1",
        "detections": [
            {
                "class_id": 2,
                "class_name": "part",
                "confidence": 0.9,
                "bbox_xyxy": [2, 3, 12, 15],
            }
        ],
    }
    assert predictor.call_args.args[1] == conf


def test_detect_returns_empty_list(api, png_bytes):
    client, predictor = api
    predictor.return_value = []
    response = client.post(
        "/v1/detect", files={"image": ("part.png", png_bytes, "image/png")}
    )
    assert response.status_code == 200
    assert response.json()["detections"] == []


@pytest.mark.parametrize(
    ("upload", "conf", "expected"),
    [
        ("text", "0.5", 400),
        ("missing", "0.5", 422),
        ("png", "-0.1", 422),
        ("png", "1.1", 422),
    ],
)
def test_detect_rejects_invalid_request(api, png_bytes, upload, conf, expected):
    client, predictor = api
    payloads = {"text": b"not an image", "png": png_bytes}
    files = (
        {}
        if upload == "missing"
        else {"image": ("part.png", payloads[upload], "image/png")}
    )
    response = client.post("/v1/detect", files=files, data={"conf": conf})
    assert response.status_code == expected
    predictor.assert_not_called()


def test_health_and_model_info(api):
    client, _ = api
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    model = client.get("/v1/model")
    assert model.status_code == 200
    assert model.json() == {
        "model_version": "test-v1",
        "dataset_revision": "rev-1",
        "metrics": {"split": "real_dev", "map50": 0.8, "map50_95": 0.6},
    }


def test_smoke(png_bytes):
    """Verify HTTP inference and model metadata on the deployed API."""
    url = getenv("SMOKE_URL")
    if not url:
        pytest.skip("Set SMOKE_URL to test a running API")
    version = getenv("SMOKE_VERSION")
    assert version, "Set SMOKE_VERSION to the expected model version"

    with httpx.Client(base_url=url, timeout=15) as client:
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        model = client.get("/v1/model")
        assert model.status_code == 200
        assert ModelInfo.model_validate_json(model.content).model_version == version

        result = client.post(
            "/v1/detect", files={"image": ("part.png", png_bytes, "image/png")}
        )
        assert result.status_code == 200
        assert (
            DetectionResponse.model_validate_json(result.content).model_version
            == version
        )
