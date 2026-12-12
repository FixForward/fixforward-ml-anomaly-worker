FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

# Install the exact runtime package and fail the image build on broken dependencies,
# syntax errors, or missing runtime imports.
RUN python -m pip install --upgrade pip \
    && python -m pip install --no-cache-dir . \
    && python -m pip check \
    && python -m compileall -q src \
    && python -c "from fixforward_ml.api import app; from fixforward_ml.worker import run; print(app.title)"

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)"
CMD ["uvicorn", "fixforward_ml.api:app", "--host", "0.0.0.0", "--port", "8080"]
