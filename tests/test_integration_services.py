"""门 0 服务验收：真实 Postgres 迁移与 Qdrant collection。

本地：DXKUMA_TEST_PG_DSN / DXKUMA_TEST_QDRANT_URL 覆盖默认值。
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid

import asyncpg
import pytest

from dxkuma_agent.memory.vectors import QdrantStore

pytestmark = pytest.mark.integration

PG_DSN = os.environ.get(
    "DXKUMA_TEST_PG_DSN",
    "postgresql+asyncpg://dxkuma:dxkuma@localhost:5432/dxkuma_test",
)
QDRANT_URL = os.environ.get("DXKUMA_TEST_QDRANT_URL", "http://localhost:6333")


def alembic(command: str, revision: str) -> None:
    env = {**os.environ, "DXKUMA_PG_DSN": PG_DSN}
    subprocess.run(
        [sys.executable, "-m", "alembic", command, revision],
        check=True,
        env=env,
    )


async def table_names() -> set[str]:
    conn = await asyncpg.connect(PG_DSN.replace("postgresql+asyncpg", "postgresql"))
    try:
        rows = await conn.fetch(
            "select tablename from pg_tables where schemaname = 'public'"
        )
    finally:
        await conn.close()
    return {r["tablename"] for r in rows}


async def test_migrations_roundtrip() -> None:
    alembic("upgrade", "head")
    assert {"round", "sent", "audit"} <= await table_names()
    alembic("downgrade", "base")
    assert await table_names() == {"alembic_version"}


async def test_qdrant_collections() -> None:
    suffix = uuid.uuid4().hex[:8]
    episodic = f"test_epi_{suffix}"
    store = QdrantStore(
        QDRANT_URL, episodic=episodic, checkpoint=f"test_ckpt_{suffix}", dim=4
    )
    try:
        await store.ensure_collections()
        await store.ensure_collections()
        await store.upsert(episodic, "p1", [1.0, 0.0, 0.0, 0.0], {"x": 1})
        hits = await store.search(episodic, [1.0, 0.0, 0.0, 0.0])
        assert hits and hits[0].id == "p1"
        await store.delete(episodic, "p1")
        assert await store.search(episodic, [1.0, 0.0, 0.0, 0.0]) == []
    finally:
        for name in (episodic, f"test_ckpt_{suffix}"):
            await store._client.delete_collection(name)
        await store.close()
