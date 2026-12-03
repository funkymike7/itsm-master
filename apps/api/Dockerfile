FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3

COPY --from=ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb \
    /uv /usr/local/bin/uv

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/apps/api/src \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/api/src ./apps/api/src
COPY apps/api/docker-entrypoint.sh ./apps/api/docker-entrypoint.sh
COPY migrations ./migrations
COPY packages/api-contracts ./packages/api-contracts
COPY connectors/_sdk ./connectors/_sdk

RUN chmod +x /app/apps/api/docker-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/app/apps/api/docker-entrypoint.sh"]
