from datetime import UTC, datetime, timedelta

import pytest

from dxkuma_agent.presence.slow_interrupt import active, boost


def test_window_and_boost_decay() -> None:
    assert active(0, window_seconds=120)
    assert active(120, window_seconds=120)
    assert not active(121, window_seconds=120)
    assert boost(0, peak=0.1, half_life_seconds=60) == pytest.approx(0.1)
    assert boost(60, peak=0.1, half_life_seconds=60) == pytest.approx(0.05)
    assert boost(-1, peak=0.1, half_life_seconds=60) == pytest.approx(0.1)


async def test_slow_interrupt_service_path() -> None:
    from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
    from dxkuma_agent.runner.state import TriggerKind
    from dxkuma_agent.storage.engine import Database
    from dxkuma_agent.storage.presence import SqlPresence
    from dxkuma_agent.storage.slow_interrupt import SqlSlowInterrupt
    from tests.test_service import Committer, service

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    slow = SqlSlowInterrupt(db)
    chat = ChatKey("test", Scope.GROUP, "g1")
    seen = []

    class C(Committer):
        async def execute(self, round, *a, **kw) -> None:
            seen.append(round.trigger)
            await super().execute(round, *a, **kw)

    started = datetime.now(UTC)
    try:
        await slow.set_enabled(str(chat), True)
        await slow.touch(str(chat), now=started)
        svc, _ = service(
            C(),
            db=db,
            presence=SqlPresence(db),
            slow=slow,
            slow_window=60,
        )
        ev = InboundEvent(
            message_id="m-slow",
            chat=chat,
            sender_id="u1",
            sender_name="u",
            text="今天好热",
        )
        assert await svc.slow_interrupt(ev)
        assert seen == [TriggerKind.SLOW_INTERRUPT]
        last = await slow.last_at(str(chat))
        assert last is not None and last > started

        stale = InboundEvent(
            message_id="m-stale",
            chat=chat,
            sender_id="u1",
            sender_name="u",
            text="还有人吗",
        )
        await slow.touch(str(chat), now=started - timedelta(minutes=5))
        assert not await svc.slow_interrupt(stale)
    finally:
        await db.dispose()


async def test_slow_interrupt_burst_cap() -> None:
    from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
    from dxkuma_agent.storage.engine import Database
    from dxkuma_agent.storage.slow_interrupt import SqlSlowInterrupt
    from tests.test_service import Committer, service

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    slow = SqlSlowInterrupt(db)
    chat = ChatKey("test", Scope.GROUP, "g1")
    try:
        await slow.set_enabled(str(chat), True)
        await slow.touch(str(chat))
        svc, _ = service(Committer(), db=db, slow=slow, slow_max_per_window=2)
        results = []
        for i in range(3):
            ev = InboundEvent(
                message_id=f"m{i}",
                chat=chat,
                sender_id="u1",
                sender_name="u",
                text=f"第{i}句",
            )
            results.append(await svc.slow_interrupt(ev))
        assert results == [True, True, False]

        svc._slow_budget._hits[str(chat)].clear()
        ev = InboundEvent(
            message_id="m9", chat=chat, sender_id="u1", sender_name="u", text="又"
        )
        assert await svc.slow_interrupt(ev)
    finally:
        await db.dispose()


async def test_slow_interrupt_uses_interrupt_pool() -> None:
    from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
    from dxkuma_agent.storage.engine import Database
    from dxkuma_agent.storage.presence import SqlPresence
    from dxkuma_agent.storage.slow_interrupt import SqlSlowInterrupt
    from tests.test_service import Committer, service

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    slow = SqlSlowInterrupt(db)
    pres = SqlPresence(db)
    chat = ChatKey("test", Scope.GROUP, "g1")
    try:
        for _ in range(3):
            assert await pres.consume_budget(str(chat), capacity=3, rate=0)
        assert not await pres.consume_budget(str(chat), capacity=3, rate=0)
        await slow.set_enabled(str(chat), True)
        await slow.touch(str(chat))
        svc, _ = service(Committer(), db=db, presence=pres, slow=slow, slow_window=60)
        ev = InboundEvent(
            message_id="m-pool",
            chat=chat,
            sender_id="u1",
            sender_name="u",
            text="插一句",
        )
        assert await svc.slow_interrupt(ev)
    finally:
        await db.dispose()


async def test_slow_interrupt_respects_opt_in() -> None:
    from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
    from dxkuma_agent.storage.engine import Database
    from dxkuma_agent.storage.slow_interrupt import SqlSlowInterrupt
    from tests.test_service import Committer, service

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    slow = SqlSlowInterrupt(db)
    chat = ChatKey("test", Scope.GROUP, "g1")
    await slow.touch(str(chat))
    try:
        svc, _ = service(Committer(), db=db, slow=slow)
        ev = InboundEvent(
            message_id="m1", chat=chat, sender_id="u1", sender_name="u", text="hi"
        )
        assert not await svc.slow_interrupt(ev)
    finally:
        await db.dispose()
