FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim
RUN useradd --system --uid 10001 --no-create-home paperline \
  && mkdir -p /data/documents && chown paperline /data/documents
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY alembic.ini ./
COPY migrations ./migrations
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PAPERLINE_STORAGE_DIR=/data/documents
USER paperline
EXPOSE 8000
CMD ["paperline", "serve", "--host", "0.0.0.0", "--behind-proxy"]
