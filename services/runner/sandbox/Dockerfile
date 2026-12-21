# Sandbox for running untrusted repositories and their tests. No credentials ever enter this image or container.
FROM node:26-trixie-slim AS node
FROM eclipse-temurin:25-jdk AS jdk
FROM ghcr.io/astral-sh/uv:latest AS uv

FROM python:3.15-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ripgrep build-essential curl ca-certificates maven procps \
    && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && npm install -g pnpm yarn --silent
COPY --from=jdk /opt/java/openjdk /opt/java/openjdk
COPY --from=uv /uv /uvx /usr/local/bin/
ENV JAVA_HOME=/opt/java/openjdk PATH=/opt/java/openjdk/bin:$PATH \
    PIP_DISABLE_PIP_VERSION_CHECK=1 UV_LINK_MODE=copy UV_PYTHON_INSTALL_DIR=/opt/uv-python
RUN useradd -m -u 1000 runner && mkdir -p /tmp/home /opt/uv-python && chmod 777 /tmp/home /opt/uv-python
RUN git config --system --add safe.directory '*'
USER runner
