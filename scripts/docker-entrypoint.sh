#!/bin/sh
# prod 容器启动前自动迁移；多副本时除一个外可设 DXKUMA_SKIP_MIGRATE=1。
set -eu

if [ "${DXKUMA_ENV:-prod}" = "prod" ] && [ "${DXKUMA_SKIP_MIGRATE:-0}" != "1" ]; then
    /app/.venv/bin/python -m alembic upgrade head
fi

exec "$@"
