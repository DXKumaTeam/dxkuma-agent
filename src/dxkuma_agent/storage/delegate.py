"""委托任务落库。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import delegate_task as t


class SqlDelegate:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(
        self, chat_id: str, prompt: str, *, preemptible: bool = False
    ) -> str:
        task_id = uuid.uuid4().hex
        async with self._db.session() as s:
            await s.execute(
                t.insert().values(
                    id=task_id,
                    chat_id=chat_id,
                    prompt=prompt,
                    preemptible=preemptible,
                )
            )
        return task_id

    async def finish(self, task_id: str, *, state: str, result: str | None) -> None:
        async with self._db.session() as s:
            await s.execute(
                t.update()
                .where(t.c.id == task_id)
                .values(state=state, result=result, updated_at=datetime.now(UTC))
            )

    async def by_id(self, task_id: str) -> dict | None:
        async with self._db.session() as s:
            row = (
                (await s.execute(select(t).where(t.c.id == task_id))).mappings().first()
            )
        return dict(row) if row else None

    async def latest_running(self, chat_id: str) -> dict | None:
        async with self._db.session() as s:
            row = (
                (
                    await s.execute(
                        select(t)
                        .where(t.c.chat_id == chat_id)
                        .where(t.c.state == "running")
                        .order_by(t.c.created_at.desc())
                    )
                )
                .mappings()
                .first()
            )
        return dict(row) if row else None

    async def running(self) -> list[dict]:
        async with self._db.session() as s:
            rows = (
                (await s.execute(select(t).where(t.c.state == "running")))
                .mappings()
                .all()
            )
        return [dict(row) for row in rows]
