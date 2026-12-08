"""按键 upsert 的小工具，收敛各存储模块的 select→update/insert。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select


async def upsert(session, table, key: dict[str, Any], values: dict[str, Any]) -> None:
    clauses = [table.c[column] == value for column, value in key.items()]
    first = next(iter(key))
    exists = (
        await session.execute(select(table.c[first]).where(*clauses).limit(1))
    ).first()
    if exists:
        await session.execute(table.update().where(*clauses).values(**values))
    else:
        await session.execute(table.insert().values(**key, **values))
