"""ingest_job 表：崩溃恢复注记。"""

from __future__ import annotations

import uuid

from sqlalchemy import select, update

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import ingest_job


class SqlIngestJobs:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def enqueue(self, round_id: str, chat_id: str, error: str) -> None:
        async with self._db.session() as s:
            await s.execute(
                ingest_job.insert().values(
                    id=uuid.uuid4().hex,
                    round_id=round_id,
                    chat_id=chat_id,
                    last_error=error,
                )
            )

    async def take_note(self, chat_id: str) -> str | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(ingest_job.c.id)
                    .where(ingest_job.c.chat_id == chat_id)
                    .where(ingest_job.c.state == "pending")
                    .limit(1)
                )
            ).first()
            if row is None:
                return None
            await s.execute(
                update(ingest_job)
                .where(ingest_job.c.id == row[0])
                .values(state="noted")
            )
        return "上回合异常中断，部分记忆可能缺失"
