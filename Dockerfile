# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.10 AS uv
FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    DXKUMA_ENV=prod \
    DXKUMA_CC_BIN=/home/dxkuma/.local/bin/claude

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git ripgrep tini gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 dxkuma

WORKDIR /app
COPY --from=uv /uv /uvx /bin/

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md alembic.ini bot.py ./
COPY migrations ./migrations
COPY src ./src
COPY scripts/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN uv sync --frozen --no-dev \
    && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && apt-get purge -y gcc libc6-dev && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p data \
    && chown -R dxkuma:dxkuma /app

USER dxkuma
RUN curl -fsSL https://claude.ai/install.sh | bash \
    && mkdir -p /home/dxkuma/.claude

EXPOSE 8080
VOLUME ["/app/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -s -o /dev/null http://127.0.0.1:${PORT:-8080}/ || exit 1

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/docker-entrypoint.sh"]
CMD ["/app/.venv/bin/python", "bot.py"]
