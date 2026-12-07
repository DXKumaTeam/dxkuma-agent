"""round 表持久化。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from dxkuma_agent.runner.state import Round
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import round as round_t


class SqlRoundStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, r: Round) -> None:
        async with self._db.session() as s:
            await s.execute(
                round_t.insert().values(
                    id=r.id,
                    chat_id=r.chat_id,
                    trigger=r.trigger.value,
                    state=r.state.value,
                )
            )

    async def close(self, r: Round) -> None:
        async with self._db.session() as s:
            await s.execute(
                round_t.update()
                .where(round_t.c.id == r.id)
                .values(
                    state=r.state.value,
                    committed=r.committed,
                    braked=r.braked,
                    degraded=r.degraded,
                    closed_at=datetime.now(UTC),
                )
            )

    async def stale(self, minutes: int = 10) -> list[tuple[str, str]]:
        cutoff = datetime.now(UTC) - timedelta(minutes=minutes)
        async with self._db.session() as s:
            rows = (
                await s.execute(
                    select(round_t.c.id, round_t.c.chat_id)
                    .where(round_t.c.state.in_(["queued", "running"]))
                    .where(round_t.c.created_at < cutoff)
                )
            ).all()
        return [(r[0], r[1]) for r in rows]
