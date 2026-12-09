from collections.abc import AsyncGenerator

import pytest

from dxkuma_agent.gating.pipeline import (
    GateInput,
    TriggerKind,
    TriggerPath,
    Verdict,
    evaluate,
    level1_score,
    threshold,
)
from dxkuma_agent.memory.affect import AffectState
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.presence import SqlPresence


@pytest.fixture
async def pres() -> AsyncGenerator[SqlPresence]:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield SqlPresence(db)
    await db.dispose()


def g(
    kind=TriggerKind.EVENT,
    path=TriggerPath.REACTIVE,
    fam=0.0,
    level=1.0,
    affect=None,
) -> GateInput:
    return GateInput("c", kind, path, fam, affect or AffectState(), level)


def test_scores() -> None:
    assert level1_score(g()) == float("inf")
    s = level1_score(g(TriggerKind.PERIODIC, fam=0.5))
    assert s == pytest.approx(0.6 + 0.15)
    s2 = level1_score(g(TriggerKind.PERIODIC, TriggerPath.IMMEDIATE_FOLLOWUP, 0.5))
    assert s2 == pytest.approx(0.85)


def test_threshold_affect() -> None:
    assert threshold(g(affect=AffectState(1, 1, 1))) < threshold(g())
    assert threshold(g(affect=AffectState(-1, -1, -1))) > threshold(g())
    assert 0.1 <= threshold(g()) <= 0.9


async def test_event_passes_and_consumes(pres) -> None:
    v, floor, rem = await evaluate(g(), presence=pres, capacity=3, refill=1)
    assert (v, floor) == (Verdict.PROCEED, None)
    assert rem == pytest.approx(2.0)


async def test_periodic_low_score_silent(pres) -> None:
    v, _, _ = await evaluate(
        g(TriggerKind.PERIODIC, fam=0.0, affect=AffectState(-1, -1, -1)),
        presence=pres,
        capacity=3,
        refill=1,
    )
    assert v is Verdict.SILENT_LEVEL1


async def test_empty_budget_silent(pres) -> None:
    for _ in range(3):
        await evaluate(g(), presence=pres, capacity=3, refill=0)
    v, _, _ = await evaluate(g(), presence=pres, capacity=3, refill=0)
    assert v is Verdict.SILENT_BUDGET


async def test_cold_floor_event(pres) -> None:
    for _ in range(3):
        await pres.consume_budget("c", capacity=3, rate=0)
    await pres.consume_budget("c", capacity=3, rate=0)
    v, floor, _ = await evaluate(g(level=0.1), presence=pres, capacity=3, refill=0)
    assert (v, floor) == (Verdict.PROCEED, 0.0)
    v2, _, _ = await evaluate(
        g(TriggerKind.PERIODIC, fam=1.0, level=0.1),
        presence=pres,
        capacity=3,
        refill=0,
    )
    assert v2 is Verdict.SILENT_BUDGET


async def test_slow_interrupt_uses_separate_pool(pres) -> None:
    for _ in range(3):
        await pres.consume_budget("c", capacity=3, rate=0)
    v, _, _ = await evaluate(
        g(path=TriggerPath.SLOW_INTERRUPT),
        presence=pres,
        capacity=3,
        refill=0,
        pool="default",
    )
    assert v is Verdict.SILENT_BUDGET
    v2, _, _ = await evaluate(
        g(path=TriggerPath.SLOW_INTERRUPT),
        presence=pres,
        capacity=2,
        refill=0,
        pool="interrupt",
    )
    assert v2 is Verdict.PROCEED


def test_environment_score_passes_default() -> None:
    s = level1_score(g(TriggerKind.ENVIRONMENT))
    assert s == pytest.approx(0.8)
    assert s >= threshold(g(TriggerKind.ENVIRONMENT))
