# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.10 AS uv
# UBI 10 仓库没有 bubblewrap；取其发行版二进制，运行时用 baseos 的 libcap/libselinux。
FROM debian:bookworm-slim AS bwrap
RUN apt-get update \
    && apt-get install -y --no-install-recommends bubblewrap \
    && rm -rf /var/lib/apt/lists/*

FROM registry.access.redhat.com/ubi10/ubi:latest

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.15 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    DXKUMA_ENV=prod \
    DXKUMA_CC_BIN=/home/dxkuma/.local/bin/claude

COPY --from=uv /uv /uvx /bin/

RUN dnf install -y --setopt=install_weak_deps=False \
        ca-certificates curl git gcc glibc-devel libcap libselinux socat \
    && curl -fsSL -o /usr/bin/tini \
        https://github.com/krallin/tini/releases/download/v0.19.0/tini-static-amd64 \
    && chmod +x /usr/bin/tini \
    && curl -fsSL \
        https://github.com/BurntSushi/ripgrep/releases/download/14.1.1/ripgrep-14.1.1-x86_64-unknown-linux-musl.tar.gz \
        | tar -xz -C /usr/local/bin --strip-components=1 \
            ripgrep-14.1.1-x86_64-unknown-linux-musl/rg \
    && uv python install 3.15 \
    && dnf clean all

COPY --from=bwrap /usr/bin/bwrap /usr/local/bin/bwrap
RUN bwrap --version

RUN useradd --create-home --uid 1000 dxkuma

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md alembic.ini bot.py ./
COPY migrations ./migrations
COPY src ./src
COPY scripts/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN uv sync --frozen --no-dev \
    && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && dnf remove -y gcc glibc-devel \
    && dnf clean all \
    && rm -rf /var/cache/dnf \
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
