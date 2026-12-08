"""tier-1 氛围 EMA：速率寄在既有 chat_activity 行上，无独立存储。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from dxkuma_agent.presence.ambient import ema, instant_rate, nudge
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import chat_activity as t


class SqlAmbient:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def beat(
        self,
        chat_id: str,
        *,
        now: datetime | None = None,
        alpha: float = 0.1,
        baseline: float = 0.05,
        gain: float = 0.3,
        limit: float = 0.02,
    ) -> float:
        """记一次到达，返回应施加的情感 nudge。"""
        now = now or datetime.now(UTC)
        async with self._db.session() as s:
            row = (
                (await s.execute(select(t).where(t.c.chat_id == chat_id)))
                .mappings()
                .first()
            )
            previous = row["ambient_rate"] if row else 0.0
            if row and row["last_activity_at"] is not None:
                last = row["last_activity_at"]
                if last.tzinfo is None:
                    last = last.replace(tzinfo=UTC)
                instant = instant_rate((now - last).total_seconds())
            else:
                instant = 1.0
            rate = ema(previous, instant, alpha=alpha)
            if row:
                await s.execute(
                    t.update()
                    .where(t.c.chat_id == chat_id)
                    .values(
                        ambient_rate=rate,
                        last_activity_at=now,
                        updated_at=now,
                    )
                )
            else:
                await s.execute(
                    t.insert().values(
                        chat_id=chat_id,
                        ambient_rate=rate,
                        last_activity_at=now,
                    )
                )
        return nudge(rate, baseline=baseline, gain=gain, limit=limit)
