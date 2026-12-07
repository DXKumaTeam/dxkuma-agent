"""忘记我 / 30 天清理。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import (
    action as action_t,
)
from dxkuma_agent.storage.tables import (
    archive as archive_t,
)
from dxkuma_agent.storage.tables import (
    audit as audit_t,
)
from dxkuma_agent.storage.tables import (
    cost as cost_t,
)
from dxkuma_agent.storage.tables import (
    decision as decision_t,
)
from dxkuma_agent.storage.tables import (
    ingest_job as ingest_t,
)
from dxkuma_agent.storage.tables import (
    round as round_t,
)
from dxkuma_agent.storage.tables import (
    sent as sent_t,
)

SHORT_TABLES = (sent_t, action_t, round_t, decision_t, ingest_t, audit_t, cost_t)
CLEAN_TABLES = (sent_t, action_t, decision_t, cost_t)


async def forget_chat(db: Database, vectors, chat_id: str) -> dict[str, int]:
    async with db.session() as s:
        ids = [
            r[0]
            for r in (
                await s.execute(
                    select(archive_t.c.id).where(archive_t.c.chat_id == chat_id)
                )
            ).all()
        ]
        counts: dict[str, int] = {}
        for table in (*SHORT_TABLES, archive_t):
            result = await s.execute(delete(table).where(table.c.chat_id == chat_id))
            counts[table.name] = result.rowcount or 0
    for point in ids:
        await vectors.delete("checkpoint", point)
    return counts


async def cleanup(db: Database, vectors, days: int = 30) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    async with db.session() as s:
        archive_ids = [
            r[0]
            for r in (
                await s.execute(
                    select(archive_t.c.id).where(archive_t.c.created_at < cutoff)
                )
            ).all()
        ]
        removed = 0
        for table in CLEAN_TABLES:
            result = await s.execute(delete(table).where(table.c.created_at < cutoff))
            removed += result.rowcount or 0
        result = await s.execute(delete(audit_t).where(audit_t.c.ts < cutoff))
        cost_result = await s.execute(
            delete(cost_t).where(cost_t.c.created_at < cutoff)
        )
        removed += (result.rowcount or 0) + (cost_result.rowcount or 0)
        result = await s.execute(
            delete(archive_t).where(archive_t.c.created_at < cutoff)
        )
        removed += result.rowcount or 0
    for point in archive_ids:
        await vectors.delete("checkpoint", point)
    return removed
