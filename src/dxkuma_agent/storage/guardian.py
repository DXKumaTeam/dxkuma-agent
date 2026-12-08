"""监护人名单持久化。"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, insert, select
from sqlalchemy.exc import IntegrityError

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import guardian as t


class SqlGuardians:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def count(self) -> int:
        async with self._db.session() as s:
            value = await s.execute(select(func.count()).select_from(t))
        return int(value.scalar_one())

    async def exists(self, user_id: str) -> bool:
        async with self._db.session() as s:
            row = (
                await s.execute(select(t.c.user_id).where(t.c.user_id == user_id))
            ).scalar_one_or_none()
        return row is not None

    async def all(self) -> list[str]:
        async with self._db.session() as s:
            rows = await s.execute(select(t.c.user_id).order_by(t.c.user_id))
        return list(rows.scalars())

    async def add(self, user_id: str) -> None:
        try:
            async with self._db.session() as s:
                await s.execute(insert(t).values(user_id=user_id))
        except IntegrityError:
            pass

    async def remove(self, user_id: str) -> bool:
        async with self._db.session() as s:
            result = cast(
                "CursorResult[Any]",
                await s.execute(delete(t).where(t.c.user_id == user_id)),
            )
        return bool(result.rowcount)

    async def seed(self, ids: Iterable[str]) -> int:
        """仅空名单时用 config 引导，避免每次启动覆盖运行时增删。"""
        if await self.count() > 0:
            return 0
        added = 0
        for user_id in dict.fromkeys(x.strip() for x in ids if x.strip()):
            await self.add(user_id)
            added += 1
        return added
