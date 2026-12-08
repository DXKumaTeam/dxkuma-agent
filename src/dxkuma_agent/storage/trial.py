"""测试期会话白名单：只有名单内会话（及管理员私聊）放行。"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import CursorResult, delete, insert, select
from sqlalchemy.exc import IntegrityError

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import trial_whitelist as t


class SqlTrialWhitelist:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def exists(self, chat_id: str) -> bool:
        async with self._db.session() as s:
            row = (
                await s.execute(select(t.c.chat_id).where(t.c.chat_id == chat_id))
            ).scalar_one_or_none()
        return row is not None

    async def all(self) -> list[str]:
        async with self._db.session() as s:
            rows = await s.execute(select(t.c.chat_id).order_by(t.c.chat_id))
        return list(rows.scalars())

    async def add(self, chat_id: str) -> None:
        try:
            async with self._db.session() as s:
                await s.execute(insert(t).values(chat_id=chat_id))
        except IntegrityError:
            pass

    async def remove(self, chat_id: str) -> bool:
        async with self._db.session() as s:
            result = cast(
                "CursorResult[Any]",
                await s.execute(delete(t).where(t.c.chat_id == chat_id)),
            )
        return bool(result.rowcount)
