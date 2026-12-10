"""离线回放决策快照：候选参数重算级一裁决并出指标（ADR-0011 §7）。

只回放级一门（分数/阈值），沉默预算阶段依赖当时 presence 状态，不重算：
录制为 `silent_budget` 的样本按"级一已过"参与对比，`proceed` 记为正例。
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from dxkuma_agent.gating.pipeline import (
    GateInput,
    TriggerKind,
    TriggerPath,
    level1_score,
    threshold,
)
from dxkuma_agent.memory.affect import AffectState

GATE_KINDS = frozenset({"proceed", "silent"})
OVERRIDABLE = ("level1_base", "followup_bonus", "familiarity_weight", "threshold_base")


class ReplayError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class GateRecord:
    round_id: str | None
    kind: str
    payload: dict[str, Any]

    @property
    def recorded_pass(self) -> bool:
        return self.kind == "proceed"


@dataclass(frozen=True, slots=True)
class Outcome:
    sends: int = 0
    addressed: int = 0

    @property
    def false_trigger(self) -> bool:
        return self.sends == 0 and self.addressed == 0


@dataclass(frozen=True, slots=True)
class Report:
    total: int
    replayed: int
    skipped: int
    bad_lines: int
    changed: int
    recorded_pass: int
    candidate_pass: int
    with_outcome: int
    false_triggers: int
    recorded_with_outcome: int
    recorded_false_triggers: int

    @property
    def false_trigger_rate(self) -> float | None:
        return self.false_triggers / self.with_outcome if self.with_outcome else None

    @property
    def recorded_false_trigger_rate(self) -> float | None:
        return (
            self.recorded_false_triggers / self.recorded_with_outcome
            if self.recorded_with_outcome
            else None
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "replayed": self.replayed,
            "skipped": self.skipped,
            "bad_lines": self.bad_lines,
            "changed_verdict": self.changed,
            "recorded_pass": self.recorded_pass,
            "candidate_pass": self.candidate_pass,
            "false_trigger_rate": self.false_trigger_rate,
            "recorded_false_trigger_rate": self.recorded_false_trigger_rate,
        }


def load_jsonl(path: Path) -> tuple[list[dict[str, Any]], int]:
    """读 JSONL；坏行计数跳过，不因一行中断。"""
    rows: list[dict[str, Any]] = []
    bad = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(value, dict):
            rows.append(value)
        else:
            bad += 1
    return rows, bad


def parse_gate(row: Mapping[str, Any]) -> GateRecord | None:
    if row.get("kind") not in GATE_KINDS:
        return None
    payload = row.get("payload")
    return GateRecord(
        str(row.get("round_id") or "") or None,
        str(row["kind"]),
        dict(payload) if isinstance(payload, Mapping) else {},
    )


def parse_outcome(row: Mapping[str, Any]) -> tuple[str, Outcome] | None:
    round_id = str(row.get("round_id") or "")
    payload = row.get("payload")
    if not round_id or not isinstance(payload, Mapping):
        return None
    addressed = payload.get("addressed") or []
    return (
        round_id,
        Outcome(
            sends=int(payload.get("sends") or 0),
            addressed=len(addressed),
        ),
    )


def gate_input(record: GateRecord) -> GateInput:
    affect = record.payload.get("affect") or {}
    try:
        kind = TriggerKind(str(record.payload.get("trigger_kind")))
    except ValueError:
        kind = TriggerKind.EVENT
    try:
        path = TriggerPath(str(record.payload.get("trigger_path")))
    except ValueError:
        path = TriggerPath.REACTIVE
    return GateInput(
        chat_id="",
        trigger_kind=kind,
        trigger_path=path,
        familiarity=float(record.payload.get("familiarity") or 0.0),
        affect=AffectState(
            float(affect.get("valence") or 0.0),
            float(affect.get("energy") or 0.0),
            float(affect.get("dominance") or 0.0),
        ),
        unlock_level=float(record.payload.get("unlock_level") or 0.0),
        reflection_offset=float(record.payload.get("reflection_offset") or 0.0),
    )


def validate_overrides(overrides: Mapping[str, Any]) -> None:
    unknown = set(overrides) - set(OVERRIDABLE)
    if unknown:
        raise ReplayError(f"不可覆盖字段：{sorted(unknown)}")


def replay(
    rows: Iterable[Mapping[str, Any]],
    *,
    outcomes: Mapping[str, Outcome] | None = None,
    overrides: Mapping[str, float] | None = None,
    bad_lines: int = 0,
) -> Report:
    overrides = overrides or {}
    validate_overrides(overrides)
    outcomes = outcomes or {}
    total = replayed = skipped = changed = recorded_pass = candidate_pass = 0
    with_outcome = false_triggers = recorded_with_outcome = recorded_false = 0
    for row in rows:
        total += 1
        record = parse_gate(row)
        if record is None:
            skipped += 1
            continue
        replayed += 1
        g = replace(gate_input(record), **overrides)
        candidate = level1_score(g) >= threshold(g)
        candidate_pass += int(candidate)
        recorded_pass += int(record.recorded_pass)
        changed += int(candidate != record.recorded_pass)
        outcome = outcomes.get(record.round_id or "")
        if outcome is not None and candidate:
            with_outcome += 1
            false_triggers += int(outcome.false_trigger)
        if outcome is not None and record.recorded_pass:
            recorded_with_outcome += 1
            recorded_false += int(outcome.false_trigger)
    return Report(
        total=total,
        replayed=replayed,
        skipped=skipped,
        bad_lines=bad_lines,
        changed=changed,
        recorded_pass=recorded_pass,
        candidate_pass=candidate_pass,
        with_outcome=with_outcome,
        false_triggers=false_triggers,
        recorded_with_outcome=recorded_with_outcome,
        recorded_false_triggers=recorded_false,
    )


def render(report: Report) -> str:
    def rate(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1%}"

    return "\n".join(
        (
            f"样本 {report.total}，可回放 {report.replayed}，跳过 {report.skipped}"
            f"（坏行 {report.bad_lines}）",
            f"录制放行 {report.recorded_pass}；候选放行 {report.candidate_pass}；"
            f"裁决改变 {report.changed}",
            f"候选误触发率：{rate(report.false_trigger_rate)}"
            f"（{report.false_triggers}/{report.with_outcome}）",
            f"录制误触发率：{rate(report.recorded_false_trigger_rate)}"
            f"（{report.recorded_false_triggers}/{report.recorded_with_outcome}）",
            "注：只回放级一门，沉默预算阶段未重算。",
        )
    )
