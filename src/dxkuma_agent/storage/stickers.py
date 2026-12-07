"""贴纸学习开关与学到的贴纸库。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import learned_sticker as learned_t
from dxkuma_agent.storage.tables import sticker_learning as learn_t


class SqlStickers:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def enabled(self, chat_id: str) -> bool:
        async with self._db.session() as s:
            value = (
                await s.execute(
                    select(learn_t.c.enabled).where(learn_t.c.chat_id == chat_id)
                )
            ).scalar_one_or_none()
        return bool(value)

    async def set_enabled(self, chat_id: str, enabled: bool) -> None:
        async with self._db.session() as s:
            exists = (
                await s.execute(
                    select(learn_t.c.chat_id).where(learn_t.c.chat_id == chat_id)
                )
            ).first()
            if exists:
                await s.execute(
                    learn_t.update()
                    .where(learn_t.c.chat_id == chat_id)
                    .values(enabled=enabled, updated_at=datetime.now(UTC))
                )
            else:
                await s.execute(
                    learn_t.insert().values(chat_id=chat_id, enabled=enabled)
                )

    async def known(self, chat_id: str, sticker_ref: str) -> bool:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(learned_t.c.id)
                    .where(learned_t.c.chat_id == chat_id)
                    .where(learned_t.c.sticker_ref == sticker_ref)
                    .limit(1)
                )
            ).first()
        return row is not None

    async def learn(self, chat_id: str, sticker_ref: str, meaning: str) -> None:
        async with self._db.session() as s:
            await s.execute(
                learned_t.insert().values(
                    id=uuid.uuid4().hex,
                    chat_id=chat_id,
                    sticker_ref=sticker_ref,
                    meaning=meaning,
                )
            )

    async def search(self, chat_id: str, query: str, limit: int = 5) -> list:
        like = f"%{query}%"
        async with self._db.session() as s:
            return (
                (
                    await s.execute(
                        select(learned_t)
                        .where(learned_t.c.chat_id == chat_id)
                        .where(learned_t.c.meaning.ilike(like))
                        .order_by(learned_t.c.created_at.desc())
                        .limit(limit)
                    )
                )
                .mappings()
                .all()
            )

    async def all(self, chat_id: str, limit: int = 20) -> list:
        async with self._db.session() as s:
            return (
                (
                    await s.execute(
                        select(learned_t)
                        .where(learned_t.c.chat_id == chat_id)
                        .order_by(learned_t.c.created_at.desc())
                        .limit(limit)
                    )
                )
                .mappings()
                .all()
            )
