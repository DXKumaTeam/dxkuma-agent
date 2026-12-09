"""存在感持久化：解锁档、沉默预算、活跃时间、未回应。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import RowMapping, delete, select

from dxkuma_agent.presence.budget import BudgetState, try_consume
from dxkuma_agent.presence.cold_start import level
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import chat_activity as act_t
from dxkuma_agent.storage.tables import chat_unlock as unlock_t
from dxkuma_agent.storage.tables import silence_budget as budget_t
from dxkuma_agent.storage.tables import unanswered as un_t
from dxkuma_agent.storage.upsert import upsert


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class SqlPresence:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def touch(self, chat_id: str, *, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        async with self._db.session() as s:
            await upsert(
                s,
                act_t,
                {"chat_id": chat_id},
                {"last_activity_at": now, "updated_at": now},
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

    @staticmethod
    def _budget_cols(pool: str):
        if pool == "interrupt":
            return budget_t.c.interrupt_tokens, budget_t.c.interrupt_updated_at
        return budget_t.c.tokens, budget_t.c.updated_at

    async def consume_budget(
        self,
        chat_id: str,
        *,
        capacity: float,
        rate: float,
        cost: float = 1.0,
        now: float | None = None,
        pool: str = "default",
    ) -> bool:
        tokens_col, updated_col = self._budget_cols(pool)
        now = now or datetime.now(UTC).timestamp()
        async with self._db.session() as s:
            row = (
                (await s.execute(select(budget_t).where(budget_t.c.chat_id == chat_id)))
                .mappings()
                .first()
            )
            raw_tokens = row[tokens_col.name] if row else None
            state = (
                BudgetState(raw_tokens, _aware(row[updated_col.name]).timestamp())
                if row and raw_tokens is not None and row[updated_col.name] is not None
                else BudgetState(capacity, now)
            )
            state, ok = try_consume(state, now, capacity=capacity, rate=rate, cost=cost)
            values = {
                tokens_col.name: state.tokens,
                updated_col.name: datetime.fromtimestamp(state.updated_at, UTC),
            }
            if row:
                await s.execute(
                    budget_t.update()
                    .where(budget_t.c.chat_id == chat_id)
                    .values(values)
                )
            else:
                if pool == "interrupt":
                    values["tokens"] = None
                    values["updated_at"] = values[updated_col.name]
                else:
                    values["interrupt_tokens"] = None
                    values["interrupt_updated_at"] = values[updated_col.name]
                await s.execute(budget_t.insert().values(chat_id=chat_id, **values))
        return ok

    async def budget_tokens(
        self, chat_id: str, *, pool: str = "default"
    ) -> float | None:
        tokens_col, _ = self._budget_cols(pool)
        async with self._db.session() as s:
            return (
                await s.execute(select(tokens_col).where(budget_t.c.chat_id == chat_id))
            ).scalar_one_or_none()

    async def drain_budget(self, chat_id: str, *, pool: str = "default") -> None:
        tokens_col, updated_col = self._budget_cols(pool)
        async with self._db.session() as s:
            exists = (
                await s.execute(
                    select(budget_t.c.chat_id).where(budget_t.c.chat_id == chat_id)
                )
            ).first()
            values = {tokens_col.name: 0.0, updated_col.name: datetime.now(UTC)}
            if exists:
                await s.execute(
                    budget_t.update()
                    .where(budget_t.c.chat_id == chat_id)
                    .values(values)
                )
            else:
                await s.execute(budget_t.insert().values(chat_id=chat_id, **values))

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

    async def unanswered(self, chat_id: str) -> list[RowMapping]:
        async with self._db.session() as s:
            rows = (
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
        return list(rows)
