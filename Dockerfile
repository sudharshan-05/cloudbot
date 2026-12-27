# syntax=docker/dockerfile:1
#
# Multi-stage build:
#   base    - Python + app dependencies + app code (shared by both stages)
#   test    - base + pytest + tests   ->  docker build --target test -t chatbot-test .
#   runtime - base + non-root user + gunicorn (the default, last stage)
#
# Each instruction creates a layer. Layers are cached, so files that change
# rarely (requirements.txt) are copied BEFORE files that change often (code).
# Editing app.py then only rebuilds the last few layers.

FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py ai_client.py storage.py ./
COPY templates/ templates/
COPY static/ static/


FROM base AS test
COPY requirements-dev.txt pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY tests/ tests/
CMD ["python", "-m", "pytest", "-v"]


FROM base AS runtime

# Never run the app as root inside the container.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 5000

# Docker marks the container "unhealthy" if /api/health stops answering 200.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/api/health', timeout=4)"]

# gunicorn is a production WSGI server (Flask's built-in server is for development only).
# gthread workers suit this app: most time is spent waiting for the AI API.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--worker-class", "gthread", "--workers", "2", "--threads", "4", "--timeout", "120", "--access-logfile", "-", "app:create_app()"]
