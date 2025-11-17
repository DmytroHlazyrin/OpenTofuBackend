###########################################
# Base image with uv
###########################################
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    UV_SYSTEM_PYTHON=1

RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock* ./

###########################################
# Dev image
###########################################
FROM base AS dev
RUN uv sync --all-extras --dev --frozen
COPY . .
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--reload"]

###########################################
# Builder (prod deps only)
###########################################
FROM base AS builder
RUN uv sync --frozen --no-dev --all-extras
COPY . .

###########################################
# Final PROD using distroless
###########################################
FROM gcr.io/distroless/python3-debian12 AS prod

WORKDIR /app

# Copy environment and app code
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/app /app/app

ENV PYTHONPATH=/app \
    PATH="/app/.venv/bin:${PATH}" \
    PORT=8000

EXPOSE 8000

CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", "app.main:app", "--bind", "0.0.0.0:8000", "--workers=3"]
