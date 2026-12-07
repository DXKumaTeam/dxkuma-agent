"""启动恢复：悬挂回合标失败并留注记。"""

from __future__ import annotations

from datetime import UTC, datetime

from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.ingest import SqlIngestJobs
from dxkuma_agent.storage.rounds import SqlRoundStore
from dxkuma_agent.storage.tables import round as round_t


async def recover_stale(db: Database, audit: AuditSink, *, minutes: int = 10) -> int:
    rows = await SqlRoundStore(db).stale(minutes)
    jobs = SqlIngestJobs(db)
    async with db.session() as s:
        for round_id, chat_id in rows:
            await s.execute(
                round_t.update()
                .where(round_t.c.id == round_id)
                .values(state="failed", closed_at=datetime.now(UTC))
            )
            await jobs.enqueue(round_id, chat_id, "stale_round")
            await audit.write("round_recovered", round_id=round_id, chat_id=chat_id)
    return len(rows)
