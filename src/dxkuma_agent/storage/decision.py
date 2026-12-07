"""决策快照（结构化 payload，供 /why 与离线评估）。"""

from __future__ import annotations

import uuid
from typing import Any

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import decision as decision_t


class SqlDecisions:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def write(
        self,
        chat_id: str,
        *,
        kind: str,
        trigger_path: str | None = None,
        round_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        async with self._db.session() as s:
            await s.execute(
                decision_t.insert().values(
                    id=uuid.uuid4().hex,
                    chat_id=chat_id,
                    round_id=round_id,
                    kind=kind,
                    trigger_path=trigger_path,
                    payload=payload or {},
                )
            )

    async def latest(self, chat_id: str) -> dict | None:
        from sqlalchemy import select

        async with self._db.session() as s:
            row = (
                (
                    await s.execute(
                        select(decision_t)
                        .where(decision_t.c.chat_id == chat_id)
                        .order_by(decision_t.c.created_at.desc())
                        .limit(1)
                    )
                )
                .mappings()
                .first()
            )
        return dict(row) if row else None
