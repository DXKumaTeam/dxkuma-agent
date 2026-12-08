from dxkuma_agent.memory.sent_log import InMemorySentLog
from dxkuma_agent.runner.self_control import RateBudget
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.sent_log import SqlSentLog


def test_budget_limits_and_refills() -> None:
    budget = RateBudget(2)
    assert budget.allow("c", now=0)
    assert budget.allow("c", now=1)
    assert not budget.allow("c", now=2)
    assert budget.allow("c", now=61)
    assert budget.allow("other", now=61)


def test_budget_zero_is_unlimited() -> None:
    budget = RateBudget(0)
    for i in range(100):
        assert budget.allow("c", now=i)


async def test_sent_control_fields() -> None:
    log = InMemorySentLog()
    key = (await log.reserve("k", round_id="r", chat_id="c", content="x")).key
    rec = await log.by_key("k")
    assert rec is not None and not rec.recalled and rec.edit_count == 0
    await log.bump_edit(key)
    await log.mark_recalled(key)
    await log.update_content(key, "y")
    rec = await log.by_key("k")
    assert rec is not None and rec.recalled and rec.edit_count == 1
    assert rec.content == "y"
    await log.release(key)
    assert await log.by_key("k") is None


async def test_sql_sent_control_fields() -> None:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    try:
        log = SqlSentLog(db)
        key = (await log.reserve("k", round_id="r", chat_id="c", content="x")).key
        await log.bump_edit(key)
        await log.mark_recalled(key)
        rec = await log.by_key(key)
        assert rec is not None
        assert rec.recalled and rec.edit_count == 1 and rec.sent_at is not None
    finally:
        await db.dispose()
