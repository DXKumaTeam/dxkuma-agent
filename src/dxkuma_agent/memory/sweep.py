"""补扫：把漏掉的 event/archive 原文补 embedding 并标记，失败留给下一轮。"""

from __future__ import annotations

from sqlalchemy import select

from dxkuma_agent.memory.embedding import Embedder
from dxkuma_agent.memory.vectors import VectorStore
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import archive as archive_t
from dxkuma_agent.storage.tables import event as event_t


async def sweep_embeddings(
    db: Database,
    vectors: VectorStore,
    embedder: Embedder,
    *,
    episodic: str,
    checkpoint: str,
    batch_limit: int = 16,
) -> int:
    async with db.session() as s:
        events = (
            await s.execute(
                select(event_t)
                .where(event_t.c.embedded.is_(False))
                .order_by(event_t.c.created_at, event_t.c.id)
                .limit(batch_limit)
            )
        ).all()
        archives = (
            await s.execute(
                select(archive_t)
                .where(archive_t.c.embedded.is_(False))
                .order_by(archive_t.c.created_at, archive_t.c.id)
                .limit(batch_limit)
            )
        ).all()
    total = 0
    if events:
        vectors_batch = await embedder.embed([e.description for e in events])
        async with db.session() as s:
            for e, vector in zip(events, vectors_batch, strict=True):
                await vectors.upsert(
                    episodic,
                    e.id,
                    vector,
                    {
                        "kind": "event",
                        "id": e.id,
                        "importance": e.importance,
                        "sensitivity": e.sensitivity,
                        "source_ctx": e.source_ctx or e.chat_id,
                        "participants": list(e.participants or []),
                        "mood": e.mood,
                        "occurred_at": e.occurred_at.isoformat(),
                        "chat_id": e.chat_id,
                    },
                )
                await s.execute(
                    event_t.update().where(event_t.c.id == e.id).values(embedded=True)
                )
        total += len(events)
    if archives:
        vectors_batch = await embedder.embed([a.content for a in archives])
        async with db.session() as s:
            for a, vector in zip(archives, vectors_batch, strict=True):
                await vectors.upsert(
                    checkpoint,
                    a.id,
                    vector,
                    {
                        "kind": "archive",
                        "chat_id": a.chat_id,
                        "role": a.role,
                        "sender_id": a.sender_id,
                        "occurred_at": a.occurred_at.isoformat(),
                    },
                )
                await s.execute(
                    archive_t.update()
                    .where(archive_t.c.id == a.id)
                    .values(embedded=True)
                )
        total += len(archives)
    return total
