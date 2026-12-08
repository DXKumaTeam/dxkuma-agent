"""群内插句嘴开关与最近交互时刻。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import slow_interrupt as t


class SqlSlowInterrupt:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def enabled(self, chat_id: str) -> bool:
        async with self._db.session() as s:
            value = (
                await s.execute(select(t.c.enabled).where(t.c.chat_id == chat_id))
            ).scalar_one_or_none()
        return bool(value)

    async def set_enabled(self, chat_id: str, enabled: bool) -> None:
        async with self._db.session() as s:
            row = (
                await s.execute(select(t.c.chat_id).where(t.c.chat_id == chat_id))
            ).first()
            if row:
                await s.execute(
                    t.update()
                    .where(t.c.chat_id == chat_id)
                    .values(enabled=enabled, updated_at=datetime.now(UTC))
                )
            else:
                await s.execute(t.insert().values(chat_id=chat_id, enabled=enabled))

    async def touch(self, chat_id: str, *, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        async with self._db.session() as s:
            row = (
                await s.execute(select(t.c.chat_id).where(t.c.chat_id == chat_id))
            ).first()
            if row:
                await s.execute(
                    t.update()
                    .where(t.c.chat_id == chat_id)
                    .values(last_at=now, updated_at=now)
                )
            else:
                await s.execute(t.insert().values(chat_id=chat_id, last_at=now))

    async def last_at(self, chat_id: str) -> datetime | None:
        async with self._db.session() as s:
            value = (
                await s.execute(select(t.c.last_at).where(t.c.chat_id == chat_id))
            ).scalar_one_or_none()
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value
