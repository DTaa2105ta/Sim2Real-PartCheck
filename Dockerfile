FROM ghcr.io/astral-sh/uv:0.13.10 AS uv
FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --locked --no-dev --group serve --no-editable
COPY --chmod=644 best.onnx report.json ./

ARG MODEL_VERSION
ENV PARTCHECK_MODEL_VERSION=${MODEL_VERSION} \
    PARTCHECK_MODEL_PATH=/app/best.onnx \
    PARTCHECK_REPORT_PATH=/app/report.json \
    YOLO_AUTOINSTALL=False \
    YOLO_CONFIG_DIR=/tmp/Ultralytics
USER 10001:10001
CMD ["/app/.venv/bin/uvicorn", "partcheck.api:app", "--host", "0.0.0.0", "--port", "8000"]
