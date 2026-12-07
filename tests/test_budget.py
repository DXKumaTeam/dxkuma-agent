import pytest

from dxkuma_agent.presence.budget import BudgetState, refill, scale, try_consume


def test_scale_monotone() -> None:
    assert scale(0) == 0.3
    assert scale(0.5) == pytest.approx(0.65)
    assert scale(1) == 1.0


def test_refill_capped() -> None:
    st = BudgetState(0.0, 100.0)
    assert refill(st, 1000.0, capacity=3, rate=1).tokens == 3
    assert refill(st, 101.0, capacity=3, rate=1).tokens == 1


def test_consume_boundary() -> None:
    st = BudgetState(1.0, 0.0)
    st2, ok = try_consume(st, 0.0, capacity=3, rate=1)
    assert ok and st2.tokens == 0
    _st3, ok = try_consume(st2, 0.0, capacity=3, rate=1)
    assert not ok
