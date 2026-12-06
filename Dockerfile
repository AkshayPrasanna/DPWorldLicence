# One image: FastAPI serves the API and the built React app on a single port.

# ---- Stage 1: build the frontend ---------------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---- Stage 2: runtime --------------------------------------------------------------------------
FROM python:3.12-slim
# Tesseract does the OCR; "eng" is the only language the app uses.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist

# Run as an unprivileged user; /data holds the SQLite file and the uploaded images (mount a volume).
RUN useradd --create-home --uid 10001 app && mkdir /data && chown app /data
USER app
ENV DATA_DIR=/data FRONTEND_DIR=/app/frontend/dist PYTHONUNBUFFERED=1
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/api/health')"
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
