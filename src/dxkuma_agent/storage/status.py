"""输入状态最新时刻（纯参考事实）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import typing_status as t


class SqlTyping:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def touch(self, user_id: str, *, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        async with self._db.session() as s:
            row = (
                await s.execute(select(t.c.user_id).where(t.c.user_id == user_id))
            ).first()
            if row:
                await s.execute(t.update().where(t.c.user_id == user_id).values(at=now))
            else:
                await s.execute(t.insert().values(user_id=user_id, at=now))

    async def active(
        self, user_id: str, *, ttl_seconds: float = 10.0, now: datetime | None = None
    ) -> bool:
        now = now or datetime.now(UTC)
        async with self._db.session() as s:
            at = (
                await s.execute(select(t.c.at).where(t.c.user_id == user_id))
            ).scalar_one_or_none()
        if at is None:
            return False
        if at.tzinfo is None:
            at = at.replace(tzinfo=UTC)
        return now - at <= timedelta(seconds=ttl_seconds)
