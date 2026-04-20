FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY src ./src

RUN uv sync --no-dev --frozen

RUN groupadd --system app && useradd --system --gid app --home /app app \
 && mkdir -p /data/exports \
 && chown -R app:app /app /data
USER app

EXPOSE 7700

ENV MCP_TRANSPORT=http \
    HOST=0.0.0.0 \
    PORT=7700

ENTRYPOINT ["owui-control-mcp"]
