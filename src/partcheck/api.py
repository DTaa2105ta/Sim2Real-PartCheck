"""Serve a YOLO detection model over HTTP."""

from collections.abc import Callable, Mapping
from contextlib import asynccontextmanager
from functools import partial
from os import environ
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from PIL import Image
from PIL.Image import open as open_image
from pydantic import BaseModel, Field


class Detection(BaseModel):
    class_id: int
    class_name: str
    confidence: float
    bbox_xyxy: tuple[float, float, float, float]


class DetectionResponse(BaseModel):
    model_version: str
    latency_ms: float
    detections: list[Detection]


class Metrics(BaseModel):
    split: str
    map50: float = Field(ge=0, le=1)
    map50_95: float = Field(ge=0, le=1)


class EvaluationReport(Metrics):
    dataset_revision: str = Field(min_length=1)
    imgsz: int = Field(gt=0)


class ModelInfo(BaseModel):
    model_version: str = Field(min_length=1)
    dataset_revision: str
    metrics: Metrics


class Health(BaseModel):
    status: Literal["ok"] = "ok"


Predictor = Callable[[Image.Image, float], list[Detection]]


def load_predictor(path: Path, imgsz: int) -> Predictor:
    """Initialize ONNX once and return a predictor for individual images."""
    if path.suffix != ".onnx" or not path.is_file():
        raise ValueError(
            f"PARTCHECK_MODEL_PATH must point to a local .onnx file: {path}"
        )
    environ.setdefault("YOLO_AUTOINSTALL", "False")
    from ultralytics import YOLO

    model = YOLO(str(path), task="detect")
    predict = partial(model.predict, device="cpu", imgsz=imgsz, verbose=False)
    # Ultralytics sets up the backend before returning the lazy prediction stream.
    predict(source=[], stream=True).close()
    lock = Lock()

    def detect(image: Image.Image, conf: float) -> list[Detection]:
        # Ultralytics updates shared predictor arguments, including conf.
        with lock:
            result = predict(image, conf=conf)[0]
        boxes = result.boxes
        return [
            Detection(
                class_id=int(class_id),
                class_name=result.names[int(class_id)],
                confidence=confidence,
                bbox_xyxy=coordinates,
            )
            for class_id, confidence, coordinates in zip(
                boxes.cls.tolist(),
                boxes.conf.tolist(),
                boxes.xyxy.tolist(),
                strict=True,
            )
        ]

    return detect


def get_predictor(request: Request) -> Predictor:
    """Use the predictor created at startup."""
    return request.state.predictor


def create_app(
    *,
    env: Mapping[str, str] = environ,
    loader: Callable[[Path, int], Predictor] = load_predictor,
) -> FastAPI:
    """Build the API and configure its model when the server starts."""

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        report = EvaluationReport.model_validate_json(
            Path(env["PARTCHECK_REPORT_PATH"]).read_bytes()
        )
        info = ModelInfo(
            model_version=env["PARTCHECK_MODEL_VERSION"],
            dataset_revision=report.dataset_revision,
            metrics=report,
        )
        predictor = loader(Path(env["PARTCHECK_MODEL_PATH"]), report.imgsz)
        yield {"model_info": info, "predictor": predictor}

    app = FastAPI(title="Sim2Real-PartCheck", lifespan=lifespan)

    @app.get("/healthz")
    def health() -> Health:
        return Health()

    @app.get("/v1/model")
    def model_info(request: Request) -> ModelInfo:
        return request.state.model_info

    @app.post("/v1/detect", responses={400: {"description": "Invalid image"}})
    def detect(
        request: Request,
        image: Annotated[UploadFile, File()],
        predictor: Annotated[Predictor, Depends(get_predictor)],
        conf: Annotated[float, Form(ge=0, le=1)] = 0.25,
    ) -> DetectionResponse:
        try:
            # Use the Pillow decoder bound before Ultralytics imports its HEIF hook.
            with open_image(image.file) as uploaded:
                rgb = uploaded.convert("RGB")
        except (OSError, Image.DecompressionBombError) as exc:
            raise HTTPException(
                status_code=400, detail="File is not a decodable image"
            ) from exc

        started = perf_counter()
        detections = predictor(rgb, conf)
        return DetectionResponse(
            model_version=request.state.model_info.model_version,
            latency_ms=(perf_counter() - started) * 1000,
            detections=detections,
        )

    return app


app = create_app()
