"""决策快照（结构化 payload，供 /why 与离线评估）。"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import decision as decision_t


class SqlDecisions:
    def __init__(self, db: Database, *, retain_per_chat: int = 0) -> None:
        self._db = db
        self._retain = retain_per_chat

    async def write(
        self,
        chat_id: str,
        *,
        kind: str,
        trigger_path: str | None = None,
        round_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> str:
        decision_id = uuid.uuid4().hex
        async with self._db.session() as s:
            await s.execute(
                decision_t.insert().values(
                    id=decision_id,
                    chat_id=chat_id,
                    round_id=round_id,
                    kind=kind,
                    trigger_path=trigger_path,
                    payload=payload or {},
                )
            )
            if self._retain > 0:
                keep = (
                    select(decision_t.c.id)
                    .where(decision_t.c.chat_id == chat_id)
                    .order_by(decision_t.c.created_at.desc())
                    .limit(self._retain)
                )
                await s.execute(
                    delete(decision_t).where(
                        decision_t.c.chat_id == chat_id,
                        decision_t.c.id.not_in(keep),
                    )
                )
        return decision_id

    async def merge_payload(
        self, decision_id: str, patch: dict[str, Any], *, round_id: str | None = None
    ) -> None:
        async with self._db.session() as s:
            current = (
                await s.execute(
                    select(decision_t.c.payload).where(decision_t.c.id == decision_id)
                )
            ).scalar_one_or_none()
            if current is None:
                return
            values: dict[str, Any] = {"payload": {**current, **patch}}
            if round_id is not None:
                values["round_id"] = round_id
            await s.execute(
                decision_t.update()
                .where(decision_t.c.id == decision_id)
                .values(**values)
            )

    async def latest(self, chat_id: str) -> dict | None:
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
