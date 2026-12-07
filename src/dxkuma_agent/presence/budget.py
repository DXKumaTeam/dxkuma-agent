"""沉默预算令牌桶纯函数。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class BudgetState:
    tokens: float
    updated_at: float


def scale(unlock_level: float, *, floor: float = 0.3) -> float:
    return floor + (1 - floor) * max(0.0, min(1.0, unlock_level))


def refill(
    state: BudgetState, now: float, *, capacity: float, rate: float
) -> BudgetState:
    return BudgetState(
        min(capacity, state.tokens + rate * max(0.0, now - state.updated_at)), now
    )


def try_consume(
    state: BudgetState,
    now: float,
    *,
    capacity: float,
    rate: float,
    cost: float = 1.0,
) -> tuple[BudgetState, bool]:
    state = refill(state, now, capacity=capacity, rate=rate)
    if state.tokens < cost:
        return state, False
    return BudgetState(state.tokens - cost, now), True
