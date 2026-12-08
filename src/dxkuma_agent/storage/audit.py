"""audit 表的持久化审计。"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import RowMapping, select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import audit


class SqlAudit:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def write(self, kind: str, **fields: Any) -> None:
        async with self._db.session() as s:
            await s.execute(
                audit.insert().values(
                    kind=kind,
                    ts=dt.datetime.now(dt.UTC),
                    payload=fields,
                )
            )

    async def recent(
        self,
        limit: int = 50,
        *,
        chat_id: str | None = None,
        kind: str | None = None,
    ) -> list[RowMapping]:
        stmt = select(audit)
        if chat_id:
            stmt = stmt.where(audit.c.payload["chat_id"].as_string() == chat_id)
        if kind:
            stmt = stmt.where(audit.c.kind == kind)
        async with self._db.session() as s:
            stmt = stmt.order_by(audit.c.ts.desc(), audit.c.id.desc()).limit(limit)
            rows = (await s.execute(stmt)).mappings().all()
        return list(rows)
