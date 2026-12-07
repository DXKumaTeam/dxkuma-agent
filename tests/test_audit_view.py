from datetime import UTC, datetime

import pytest

from dxkuma_agent.ops.audit_view import render
from dxkuma_agent.storage.audit import SqlAudit
from dxkuma_agent.storage.engine import Database


def test_render_empty_and_payload() -> None:
    assert render([]) == "还没有审计记录。"
    text = render(
        [
            {
                "ts": datetime(2026, 1, 1, tzinfo=UTC),
                "kind": "commit",
                "payload": {"round_id": "r", "entries": 2},
            }
        ]
    )
    assert "commit" in text and "entries" in text


@pytest.fixture
async def audit() -> SqlAudit:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield SqlAudit(db)
    await db.dispose()


async def test_recent_is_desc_and_limited(audit: SqlAudit) -> None:
    for i in range(5):
        await audit.write("k", i=i)
    rows = await audit.recent(3)
    assert len(rows) == 3
    assert rows[0]["payload"]["i"] == 4
