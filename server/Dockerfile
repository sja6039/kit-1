# Kit server for the Kit container (CT 102). See docs/new-kit-host.md, "Run the Kit server".
#
# CUDA 12 with cuDNN 9: what CTranslate2 (faster-whisper) links against, and the newest CUDA
# the Titan Xp (Pascal) can use. Don't move to a CUDA 13 image.
FROM nvidia/cuda:12.9.1-cudnn-runtime-ubuntu24.04

COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /bin/uv

# Pin the Python uv installs: left to itself it takes the newest (3.15), which onnxruntime
# (faster-whisper's voice detection) has no wheels for. Keep below the cap in pyproject.toml.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PYTHON=3.13 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev

# Never run as root. History, the budget counter and downloaded models live in volumes.
RUN useradd --system --create-home kit \
    && mkdir -p /data /models \
    && chown kit:kit /data /models
USER kit
ENV KIT_DATA_DIR=/data \
    KIT_MODEL_DIR=/models

EXPOSE 8700
CMD ["/app/.venv/bin/kit-server"]
