"""统一两级门：级一零 LLM + 沉默预算。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from dxkuma_agent.memory.affect import AffectState
from dxkuma_agent.presence.budget import scale
from dxkuma_agent.presence.cold_start import is_cold_start
from dxkuma_agent.storage.presence import SqlPresence


class TriggerKind(StrEnum):
    EVENT = "event"
    ENVIRONMENT = "environment"
    PERIODIC = "periodic"


class TriggerPath(StrEnum):
    REACTIVE = "reactive"
    DRIVE_TICK = "drive_tick"
    IMMEDIATE_FOLLOWUP = "immediate_followup"
    ENVIRONMENT_SIGNAL = "environment_signal"
    SLOW_INTERRUPT = "slow_interrupt"
    CALLBACK = "callback"


class Verdict(StrEnum):
    PROCEED = "proceed"
    SILENT_LEVEL1 = "silent_level1"
    SILENT_BUDGET = "silent_budget"


@dataclass(frozen=True, slots=True)
class GateInput:
    chat_id: str
    trigger_kind: TriggerKind
    trigger_path: TriggerPath
    familiarity: float
    affect: AffectState
    unlock_level: float
    reflection_offset: float = 0.0
    level1_base: float = 0.6
    followup_bonus: float = 0.1
    familiarity_weight: float = 0.3
    threshold_base: float = 0.5
    tokens_before: float = 0.0


def level1_score(g: GateInput) -> float:
    if g.trigger_kind is TriggerKind.EVENT:
        return math.inf
    if g.trigger_kind is TriggerKind.ENVIRONMENT:
        return g.level1_base + 0.2
    return (
        g.level1_base
        + (
            g.followup_bonus
            if g.trigger_path is TriggerPath.IMMEDIATE_FOLLOWUP
            else 0.0
        )
        + g.familiarity_weight * g.familiarity
    )


def threshold(g: GateInput) -> float:
    return max(
        0.1,
        min(
            0.9,
            g.threshold_base
            - 0.2 * g.affect.dominance
            - 0.15 * g.affect.energy
            - 0.1 * g.affect.valence
            + g.reflection_offset,
        ),
    )


async def evaluate(
    g: GateInput,
    *,
    presence: SqlPresence,
    capacity: float,
    refill: float,
    floor_scale: float = 0.3,
    cost: float = 1.0,
    pool: str = "default",
) -> tuple[Verdict, float | None, float | None]:
    score = level1_score(g)
    if score < threshold(g):
        return Verdict.SILENT_LEVEL1, None, None
    scaled = scale(g.unlock_level, floor=floor_scale)
    cap = max(1.0, capacity * scaled)
    rate = refill * scaled
    ok = await presence.consume_budget(
        g.chat_id, capacity=cap, rate=rate, cost=cost, pool=pool
    )
    if not ok and is_cold_start(g.unlock_level) and g.trigger_kind is TriggerKind.EVENT:
        await presence.drain_budget(g.chat_id, pool=pool)
        return Verdict.PROCEED, 0.0, 0.0
    remaining = await presence.budget_tokens(g.chat_id, pool=pool)
    return (
        (Verdict.PROCEED, None, remaining)
        if ok
        else (Verdict.SILENT_BUDGET, None, remaining)
    )
