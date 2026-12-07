"""技能表的按名 upsert。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import skill as skill_t


class SqlSkills:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def upsert(self, name: str, content: str) -> None:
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
            else:
                await s.execute(
                    skill_t.insert().values(
                        id=uuid.uuid4().hex,
                        name=name,
                        content=content,
                        persona_version=datetime.now(UTC).isoformat(),
                    )
                )
