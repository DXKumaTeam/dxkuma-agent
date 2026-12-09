"""per-chat 运行时覆盖（/setmodel、/settool）。"""

from __future__ import annotations

import json

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import chat_setting as t

MODEL = "model"
TOOLS_OFF = "tools_off"


class SqlChatSettings:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def _get(self, chat_id: str, key: str) -> str | None:
        async with self._db.session() as s:
            return (
                await s.execute(
                    select(t.c.value).where(t.c.chat_id == chat_id, t.c.key == key)
                )
            ).scalar_one_or_none()

    async def _set(self, chat_id: str, key: str, value: str) -> None:
        async with self._db.session() as s:
            factory = (
                pg_insert
                if s.get_bind().dialect.name == "postgresql"
                else sqlite_insert
            )
            stmt = factory(t).values(chat_id=chat_id, key=key, value=value)
            await s.execute(
                stmt.on_conflict_do_update(
                    index_elements=[t.c.chat_id, t.c.key], set_={"value": value}
                )
            )

    async def model(self, chat_id: str) -> str | None:
        value = await self._get(chat_id, MODEL)
        return value or None

    async def set_model(self, chat_id: str, model: str | None) -> None:
        if model:
            await self._set(chat_id, MODEL, model)
            return
        async with self._db.session() as s:
            await s.execute(delete(t).where(t.c.chat_id == chat_id, t.c.key == MODEL))

    async def disabled_tools(self, chat_id: str) -> set[str]:
        raw = await self._get(chat_id, TOOLS_OFF)
        if not raw:
            return set()
        try:
            values = json.loads(raw)
        except ValueError:
            return set()
        return {str(x) for x in values if x}

    async def set_tool(self, chat_id: str, name: str, *, enabled: bool) -> None:
        disabled = await self.disabled_tools(chat_id)
        if enabled:
            disabled.discard(name)
        else:
            disabled.add(name)
        await self._set(chat_id, TOOLS_OFF, json.dumps(sorted(disabled)))
