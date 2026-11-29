# inkhand API container. Build from the repository root:
#   docker build -f deploy/Dockerfile -t inkhand-api .
#
# The image contains code and layouts only, never data/: your handwriting is not baked in.
# To serve your own library as the demo, mount it and set INKHAND_DEMO_LIB (see deploy/compose.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# OpenCV (headless) needs these at runtime on slim images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY layouts ./layouts
RUN pip install ".[api]"

RUN useradd --create-home --uid 10001 inkhand && mkdir -p /data && chown inkhand /data
USER inkhand

ENV INKHAND_STORE=/data \
    INKHAND_LAYOUTS=/app/layouts
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/healthz', timeout=4)"

CMD ["uvicorn", "inkhand_api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
