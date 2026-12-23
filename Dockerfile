FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml alembic.ini ./
COPY backend ./backend
COPY config ./config
COPY sample_data ./sample_data
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN pip install --no-cache-dir \
    insightface onnxruntime opencv-python-headless numpy scipy pillow \
    fastapi "uvicorn[standard]" sqlalchemy alembic pydantic-settings \
    python-multipart "pyjwt[crypto]" bcrypt httpx reportlab "psycopg[binary]"

ENV PYTHONPATH=/app/backend
ENV HOST=0.0.0.0
ENV PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD sh -c 'curl -f "http://localhost:${PORT:-8000}/health" || exit 1'

CMD ["sh", "-c", "mkdir -p /app/data/uploads /app/data/annotated && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
