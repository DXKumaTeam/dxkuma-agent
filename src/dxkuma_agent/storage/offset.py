"""proactivity offset 持久化。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import RowMapping, select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import proactivity_offset as off_t
from dxkuma_agent.storage.upsert import upsert


class SqlOffset:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, chat_id: str) -> float:
        async with self._db.session() as s:
            value = (
                await s.execute(
                    select(off_t.c.offset).where(off_t.c.chat_id == chat_id)
                )
            ).scalar_one_or_none()
        return value or 0.0

    async def all(self) -> list[RowMapping]:
        async with self._db.session() as s:
            rows = (
                (await s.execute(select(off_t.c.chat_id, off_t.c.offset)))
                .mappings()
                .all()
            )
        return list(rows)

    async def set(self, chat_id: str, value: float) -> None:
        async with self._db.session() as s:
            await upsert(
                s,
                off_t,
                {"chat_id": chat_id},
                {"offset": value, "updated_at": datetime.now(UTC)},
            )
