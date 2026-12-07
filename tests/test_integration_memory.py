"""门 2 记忆实链：PG + Qdrant + 假 embedding。"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime

import pytest

from dxkuma_agent.domain import ChatKey, Scope
from dxkuma_agent.memory.commit import CommitPayload, EventEntry, Sensitivity
from dxkuma_agent.memory.ingest import embed_commit
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.vectors import QdrantStore
from dxkuma_agent.memory.write import write_commit
from dxkuma_agent.storage.archive import ArchiveEntry, write_archive
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory

pytestmark = pytest.mark.integration

PG_DSN = os.environ.get(
    "DXKUMA_TEST_PG_DSN",
    "postgresql+asyncpg://dxkuma:dxkuma@localhost:5432/dxkuma_test",
)
QDRANT_URL = os.environ.get("DXKUMA_TEST_QDRANT_URL", "http://localhost:6333")


class Emb:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


def alembic(*args: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        check=True,
        env={**os.environ, "DXKUMA_PG_DSN": PG_DSN},
    )


async def test_commit_embed_recall_and_archive() -> None:
    alembic("upgrade", "head")
    suffix = uuid.uuid4().hex[:8]
    epi, ckpt = f"mem_epi_{suffix}", f"mem_ckpt_{suffix}"
    db = Database(PG_DSN)
    store = QdrantStore(QDRANT_URL, episodic=epi, checkpoint=ckpt, dim=4)
    try:
        await store.ensure_collections()
        chat = ChatKey("test", Scope.GROUP, "m1")
        payload = CommitPayload(
            events=[
                EventEntry(
                    participants=["u1"],
                    description="在聊钓鱼",
                    occurred_at=datetime.now(UTC),
                    importance=8,
                ),
                EventEntry(
                    participants=["u2"],
                    description="秘密",
                    occurred_at=datetime.now(UTC),
                    sensitivity=Sensitivity.SENSITIVE,
                ),
            ]
        )
        await write_commit(db, payload, "test:group:m1", round_id="r1")
        assert (
            await embed_commit(
                payload,
                round_id="r1",
                chat_id="test:group:m1",
                vectors=store,
                embedder=Emb(),
                collection=epi,
                batch_limit=16,
            )
            == 2
        )
        hits = await store.search(epi, [1.0, 0.0, 0.0, 0.0], limit=10)
        assert len(hits) == 2
        assert {h.payload["id"] for h in hits} == {e.id for e in payload.events}

        # 敏感事件跨群不可见
        from sqlalchemy import select

        from dxkuma_agent.storage.tables import event as event_t

        async with db.session() as s:
            rows = (
                await s.execute(
                    select(event_t.c.id, event_t.c.sensitivity).where(
                        event_t.c.id.in_([e.id for e in payload.events])
                    )
                )
            ).all()
        assert len(rows) == 2

        # 归档：每条一点，无敏感字段
        n = await write_archive(
            db,
            [
                ArchiveEntry(
                    chat_id=str(chat),
                    role="user",
                    content="原文",
                    occurred_at=datetime.now(UTC),
                    sender_id="u1",
                )
            ],
            vectors=store,
            embedder=Emb(),
            collection=ckpt,
        )
        assert n == 1
        assert len(await store.search(ckpt, [1.0, 0.0, 0.0, 0.0])) == 1
    finally:
        for name in (epi, ckpt):
            await store._client.delete_collection(name)
        await store.close()
        await db.dispose()


class NamedStore(QdrantStore):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._name = kwargs.get("episodic") or self._collections[0]

    async def search(self, collection, vector, *, limit=10):
        return await super().search(self._name, vector, limit=limit)


async def test_recall_visibility_real() -> None:
    """SqlMemory 用真 Qdrant episodic。"""
    alembic("upgrade", "head")
    suffix = uuid.uuid4().hex[:8]
    name = f"mem_recall_{suffix}"
    store = NamedStore(QDRANT_URL, episodic=name, checkpoint=f"x_{suffix}", dim=4)
    db = Database(PG_DSN)
    try:
        await store.ensure_collections()
        payload = CommitPayload(
            events=[
                EventEntry(
                    participants=["u1"],
                    description="秘密",
                    occurred_at=datetime.now(UTC),
                    sensitivity=Sensitivity.SENSITIVE,
                )
            ]
        )
        await write_commit(db, payload, "test:group:a", round_id="r")
        e = payload.events[0]
        await store.upsert(name, e.id, [1.0, 0, 0, 0], {"id": e.id})
        await store.upsert(name, e.id, [1.0, 0, 0, 0], {"id": e.id})
        mem = SqlMemory(db, store)
        out = await mem.recall(
            ChatKey("test", Scope.GROUP, "other"),
            "uX",
            [1.0, 0, 0, 0],
            limit=5,
            pool=10,
            weights=RecallWeights(),
        )
        assert out == []
        out = await mem.recall(
            ChatKey("test", Scope.PRIVATE, "a"),
            "u1",
            [1.0, 0, 0, 0],
            limit=5,
            pool=10,
            weights=RecallWeights(),
        )
        assert [x.description for x in out] == ["秘密"]
        assert await mem.recall(
            ChatKey("test", Scope.GROUP, "a"),
            "u9",
            [1.0, 0, 0, 0],
            limit=5,
            pool=10,
            weights=RecallWeights(),
        )
    finally:
        await store._client.delete_collection(name)
        await store.close()
        await db.dispose()
