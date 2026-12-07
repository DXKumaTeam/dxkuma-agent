"""audit 表的持久化审计。"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select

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

    async def recent(self, limit: int = 50) -> list:
        async with self._db.session() as s:
            return (
                (
                    await s.execute(
                        select(audit)
                        .order_by(audit.c.ts.desc(), audit.c.id.desc())
                        .limit(limit)
                    )
                )
                .mappings()
                .all()
            )
