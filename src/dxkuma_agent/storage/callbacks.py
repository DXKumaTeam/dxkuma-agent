"""Callback：任务完成后的一次性再入。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import callback as cb_t


class SqlCallbacks:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def add(
        self, chat_id: str, *, content: str, source: str = "task_completion"
    ) -> str:
        callback_id = uuid.uuid4().hex
        async with self._db.session() as s:
            await s.execute(
                cb_t.insert().values(
                    id=callback_id,
                    chat_id=chat_id,
                    kind=source,
                    payload={"content": content},
                    fire_at=datetime.now(UTC),
                )
            )
        return callback_id

    async def due(self, now: datetime) -> list:
        async with self._db.session() as s:
            return (
                (
                    await s.execute(
                        select(cb_t)
                        .where(cb_t.c.state == "pending")
                        .where((cb_t.c.fire_at.is_(None)) | (cb_t.c.fire_at <= now))
                        .order_by(cb_t.c.created_at)
                    )
                )
                .mappings()
                .all()
            )

    async def done(self, callback_id: str) -> None:
        async with self._db.session() as s:
            await s.execute(
                update(cb_t).where(cb_t.c.id == callback_id).values(state="delivered")
            )
