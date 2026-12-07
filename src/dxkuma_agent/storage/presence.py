"""存在感持久化：解锁档、沉默预算、活跃时间、未回应。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select

from dxkuma_agent.presence.budget import BudgetState, try_consume
from dxkuma_agent.presence.cold_start import level
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import chat_activity as act_t
from dxkuma_agent.storage.tables import chat_unlock as unlock_t
from dxkuma_agent.storage.tables import silence_budget as budget_t
from dxkuma_agent.storage.tables import unanswered as un_t


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class SqlPresence:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def touch(self, chat_id: str, *, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(act_t.c.chat_id).where(act_t.c.chat_id == chat_id)
                )
            ).first()
            if row:
                await s.execute(
                    act_t.update()
                    .where(act_t.c.chat_id == chat_id)
                    .values(last_activity_at=now, updated_at=now)
                )
            else:
                await s.execute(
                    act_t.insert().values(
                        chat_id=chat_id, last_activity_at=now, updated_at=now
                    )
                )

    async def last_activity(self, chat_id: str) -> datetime | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(act_t.c.last_activity_at).where(act_t.c.chat_id == chat_id)
                )
            ).first()
        return _aware(row[0]) if row else None

    async def unlock(self, chat_id: str) -> float:
        async with self._db.session() as s:
            row = (
                (await s.execute(select(unlock_t).where(unlock_t.c.chat_id == chat_id)))
                .mappings()
                .first()
            )
        return row["unlock_level"] if row else 0.0

    async def bump_unlock(
        self, chat_id: str, *, events: int = 0, facts: int = 0, senders: int = 0
    ) -> float:
        async with self._db.session() as s:
            row = (
                (await s.execute(select(unlock_t).where(unlock_t.c.chat_id == chat_id)))
                .mappings()
                .first()
            )
            e = (row["event_count"] if row else 0) + events
            f = (row["fact_count"] if row else 0) + facts
            d = (row["sender_count"] if row else 0) + senders
            value = level(
                events=e,
                facts=f,
                senders=d,
                previous=row["unlock_level"] if row else 0.0,
            )
            if row:
                await s.execute(
                    unlock_t.update()
                    .where(unlock_t.c.chat_id == chat_id)
                    .values(
                        unlock_level=value,
                        event_count=e,
                        fact_count=f,
                        sender_count=d,
                        updated_at=datetime.now(UTC),
                    )
                )
            else:
                await s.execute(
                    unlock_t.insert().values(
                        chat_id=chat_id,
                        unlock_level=value,
                        event_count=e,
                        fact_count=f,
                        sender_count=d,
                    )
                )
        return value

    async def consume_budget(
        self,
        chat_id: str,
        *,
        capacity: float,
        rate: float,
        cost: float = 1.0,
        now: float | None = None,
    ) -> bool:
        now = now or datetime.now(UTC).timestamp()
        async with self._db.session() as s:
            row = (
                (await s.execute(select(budget_t).where(budget_t.c.chat_id == chat_id)))
                .mappings()
                .first()
            )
            state = (
                BudgetState(row["tokens"], _aware(row["updated_at"]).timestamp())
                if row
                else BudgetState(capacity, now)
            )
            state, ok = try_consume(state, now, capacity=capacity, rate=rate, cost=cost)
            if row:
                await s.execute(
                    budget_t.update()
                    .where(budget_t.c.chat_id == chat_id)
                    .values(
                        tokens=state.tokens,
                        updated_at=datetime.fromtimestamp(state.updated_at, UTC),
                    )
                )
            else:
                await s.execute(
                    budget_t.insert().values(
                        chat_id=chat_id,
                        tokens=state.tokens,
                        updated_at=datetime.fromtimestamp(state.updated_at, UTC),
                    )
                )
        return ok

    async def drain_budget(self, chat_id: str) -> None:
        async with self._db.session() as s:
            exists = (
                await s.execute(
                    select(budget_t.c.chat_id).where(budget_t.c.chat_id == chat_id)
                )
            ).first()
            if exists:
                await s.execute(
                    budget_t.update()
                    .where(budget_t.c.chat_id == chat_id)
                    .values(tokens=0.0, updated_at=datetime.now(UTC))
                )
            else:
                await s.execute(budget_t.insert().values(chat_id=chat_id, tokens=0.0))

    async def add_unanswered(
        self, chat_id: str, message_id: str, *, sent_at: datetime | None = None
    ) -> None:
        async with self._db.session() as s:
            await s.execute(
                un_t.insert().values(
                    id=uuid.uuid4().hex,
                    chat_id=chat_id,
                    message_id=message_id,
                    sent_at=sent_at or datetime.now(UTC),
                )
            )

    async def clear_unanswered(self, chat_id: str) -> None:
        async with self._db.session() as s:
            await s.execute(delete(un_t).where(un_t.c.chat_id == chat_id))

    async def scan_unanswered(self, now: datetime) -> list:
        cutoff = now.timestamp() - 1800
        async with self._db.session() as s:
            rows = (
                (
                    await s.execute(
                        select(un_t)
                        .where(un_t.c.answered_at.is_(None))
                        .order_by(un_t.c.created_at)
                    )
                )
                .mappings()
                .all()
            )
        return [
            {**r, "sent_at": _aware(r["sent_at"])}
            for r in rows
            if _aware(r["sent_at"]).timestamp() <= cutoff
        ]

    async def advance_unanswered(self, row_id: str, stage: int) -> None:
        async with self._db.session() as s:
            await s.execute(
                un_t.update().where(un_t.c.id == row_id).values(stage=stage)
            )

    async def unanswered(self, chat_id: str) -> list:
        async with self._db.session() as s:
            return (
                (
                    await s.execute(
                        select(un_t)
                        .where(un_t.c.chat_id == chat_id)
                        .where(un_t.c.answered_at.is_(None))
                    )
                )
                .mappings()
                .all()
            )
