# Witness API and runner. Talks to the host's Docker to start one sandbox per run.
FROM ghcr.io/astral-sh/uv:latest AS uv

FROM python:3.15-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates docker-cli \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never PATH=/app/.venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY services/api/pyproject.toml services/api/
COPY services/runner/pyproject.toml services/runner/
COPY bench/pyproject.toml bench/
RUN mkdir -p services/api/src/witness_api services/runner/src/witness_runner bench/src/witness_bench \
    && uv sync --frozen --no-dev --package witness-api --no-install-workspace
COPY services/api/src services/api/src
COPY services/runner/src services/runner/src
RUN uv sync --frozen --no-dev --package witness-api
EXPOSE 8080
CMD ["uvicorn", "witness_api.main:app", "--host", "0.0.0.0", "--port", "8080"]
