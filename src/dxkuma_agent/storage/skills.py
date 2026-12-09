"""技能表：按名 upsert 与检索。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import skill as skill_t


class SqlSkills:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, name: str) -> str | None:
        async with self._db.session() as s:
            row = (
                await s.execute(select(skill_t.c.content).where(skill_t.c.name == name))
            ).scalar_one_or_none()
        return row

    async def get_by_id(self, skill_id: str) -> tuple[str, str] | None:
        async with self._db.session() as s:
            row = (
                await s.execute(
                    select(skill_t.c.name, skill_t.c.content).where(
                        skill_t.c.id == skill_id
                    )
                )
            ).first()
        return (row[0], row[1]) if row else None

    async def all(self) -> list[tuple[str, str, str]]:
        async with self._db.session() as s:
            rows = await s.execute(
                select(skill_t.c.id, skill_t.c.name, skill_t.c.content).order_by(
                    skill_t.c.created_at, skill_t.c.id
                )
            )
        return [(row[0], row[1], row[2]) for row in rows]

    async def update_by_id(self, skill_id: str, content: str) -> None:
        async with self._db.session() as s:
            await s.execute(
                skill_t.update().where(skill_t.c.id == skill_id).values(content=content)
            )

    async def delete(self, skill_id: str) -> None:
        async with self._db.session() as s:
            await s.execute(skill_t.delete().where(skill_t.c.id == skill_id))

    async def search(self, query: str, *, limit: int = 10) -> list[tuple[str, str]]:
        q = query.strip()
        async with self._db.session() as s:
            stmt = select(skill_t.c.name, skill_t.c.content)
            if q:
                like = f"%{q}%"
                stmt = stmt.where(
                    or_(skill_t.c.name.ilike(like), skill_t.c.content.ilike(like))
                )
            rows = await s.execute(
                stmt.order_by(skill_t.c.created_at.desc()).limit(limit)
            )
        return [(row[0], row[1]) for row in rows]

    async def upsert(self, name: str, content: str) -> str:
        """按名插入或更新，返回行 id。"""
        async with self._db.session() as s:
            row = (
                await s.execute(select(skill_t.c.id).where(skill_t.c.name == name))
            ).first()
            if row:
                await s.execute(
                    skill_t.update()
                    .where(skill_t.c.id == row[0])
                    .values(content=content)
                )
                return str(row[0])
            skill_id = uuid.uuid4().hex
            await s.execute(
                skill_t.insert().values(
                    id=skill_id,
                    name=name,
                    content=content,
                    persona_version=datetime.now(UTC).isoformat(),
                )
            )
            return skill_id
