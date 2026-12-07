"""跨平台拉取同意与节流。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import pull_consent as t


class SqlPull:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def enabled(self, user_id: str) -> bool:
        async with self._db.session() as s:
            return bool(
                (
                    await s.execute(select(t.c.enabled).where(t.c.user_id == user_id))
                ).scalar_one_or_none()
            )

    async def set(self, user_id: str, enabled: bool) -> None:
        async with self._db.session() as s:
            exists = (
                await s.execute(select(t.c.user_id).where(t.c.user_id == user_id))
            ).first()
            if exists:
                await s.execute(
                    t.update()
                    .where(t.c.user_id == user_id)
                    .values(enabled=enabled, updated_at=datetime.now(UTC))
                )
            else:
                await s.execute(t.insert().values(user_id=user_id, enabled=enabled))

    async def last(self, user_id: str) -> datetime | None:
        async with self._db.session() as s:
            return (
                await s.execute(
                    select(t.c.last_pulled_at).where(t.c.user_id == user_id)
                )
            ).scalar_one_or_none()

    async def mark(self, user_id: str) -> None:
        async with self._db.session() as s:
            await s.execute(
                t.update()
                .where(t.c.user_id == user_id)
                .values(last_pulled_at=datetime.now(UTC), updated_at=datetime.now(UTC))
            )
