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
    Verdict,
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
        """级一是否放行；`silent_budget` 是预算阶段拦截，级一按已过计。"""
        return (
            self.kind == "proceed"
            or self.payload.get("verdict") == Verdict.SILENT_BUDGET.value
        )

    def gate_input(self) -> GateInput:
        affect = self.payload.get("affect") or {}
        try:
            kind = TriggerKind(str(self.payload.get("trigger_kind")))
        except ValueError:
            kind = TriggerKind.EVENT
        try:
            path = TriggerPath(str(self.payload.get("trigger_path")))
        except ValueError:
            path = TriggerPath.REACTIVE
        return GateInput(
            chat_id="",
            trigger_kind=kind,
            trigger_path=path,
            familiarity=float(self.payload.get("familiarity") or 0.0),
            affect=AffectState(
                float(affect.get("valence") or 0.0),
                float(affect.get("energy") or 0.0),
                float(affect.get("dominance") or 0.0),
            ),
            unlock_level=float(self.payload.get("unlock_level") or 0.0),
            reflection_offset=float(self.payload.get("reflection_offset") or 0.0),
        )


@dataclass(frozen=True, slots=True)
class Diff:
    round_id: str | None
    recorded: bool
    candidate: bool
    score: float
    threshold: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "round_id": self.round_id,
            "recorded": self.recorded,
            "candidate": self.candidate,
            "score": self.score,
            "threshold": self.threshold,
        }


@dataclass(frozen=True, slots=True)
class Outcome:
    sends: int = 0
    addressed: int = 0

    @property
    def false_trigger(self) -> bool:
        return self.sends == 0 or self.addressed == 0


@dataclass(frozen=True, slots=True)
class Confusion:
    both_pass: int = 0
    lost_pass: int = 0
    extra_pass: int = 0
    both_silent: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "both_pass": self.both_pass,
            "lost_pass": self.lost_pass,
            "extra_pass": self.extra_pass,
            "both_silent": self.both_silent,
        }


@dataclass(frozen=True, slots=True)
class Report:
    total: int = 0
    replayed: int = 0
    skipped: int = 0
    bad_lines: int = 0
    changed: int = 0
    recorded_pass: int = 0
    candidate_pass: int = 0
    with_outcome: int = 0
    false_triggers: int = 0
    recorded_with_outcome: int = 0
    recorded_false_triggers: int = 0
    no_followup: int = 0
    confusion: Confusion = Confusion()
    diffs: tuple[Diff, ...] = ()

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
            "no_followup": self.no_followup,
            "confusion": self.confusion.as_dict(),
            "false_trigger_rate": self.false_trigger_rate,
            "recorded_false_trigger_rate": self.recorded_false_trigger_rate,
            "diffs": [d.as_dict() for d in self.diffs],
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
    total = replayed = skipped = recorded_pass = candidate_pass = 0
    with_outcome = false_triggers = recorded_with_outcome = recorded_false = 0
    no_followup = 0
    confusion = Confusion()
    diffs: list[Diff] = []
    for row in rows:
        total += 1
        record = parse_gate(row)
        if record is None:
            skipped += 1
            continue
        replayed += 1
        g = replace(record.gate_input(), **overrides)
        score = level1_score(g)
        cut = threshold(g)
        candidate = score >= cut
        candidate_pass += int(candidate)
        recorded_pass += int(record.recorded_pass)
        if candidate and record.recorded_pass:
            confusion = replace(confusion, both_pass=confusion.both_pass + 1)
        elif record.recorded_pass:
            confusion = replace(confusion, lost_pass=confusion.lost_pass + 1)
        elif candidate:
            confusion = replace(confusion, extra_pass=confusion.extra_pass + 1)
        else:
            confusion = replace(confusion, both_silent=confusion.both_silent + 1)
        if candidate != record.recorded_pass:
            diffs.append(
                Diff(record.round_id, record.recorded_pass, candidate, score, cut)
            )
        outcome = outcomes.get(record.round_id or "")
        if outcome is not None and candidate:
            with_outcome += 1
            false_triggers += int(outcome.false_trigger)
        if outcome is not None and record.recorded_pass:
            recorded_with_outcome += 1
            recorded_false += int(outcome.false_trigger)
        elif outcome is None and record.recorded_pass:
            no_followup += 1
    return Report(
        total=total,
        replayed=replayed,
        skipped=skipped,
        bad_lines=bad_lines,
        changed=confusion.lost_pass + confusion.extra_pass,
        recorded_pass=recorded_pass,
        candidate_pass=candidate_pass,
        with_outcome=with_outcome,
        false_triggers=false_triggers,
        recorded_with_outcome=recorded_with_outcome,
        recorded_false_triggers=recorded_false,
        no_followup=no_followup,
        confusion=confusion,
        diffs=tuple(diffs),
    )


def render(report: Report) -> str:
    def rate(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1%}"

    c = report.confusion
    lines = [
        f"样本 {report.total}，可回放 {report.replayed}，跳过 {report.skipped}"
        f"（坏行 {report.bad_lines}）",
        f"录制放行 {report.recorded_pass}；候选放行 {report.candidate_pass}；"
        f"裁决改变 {report.changed}",
        f"混淆矩阵：均放行 {c.both_pass}；漏放 {c.lost_pass}；"
        f"多放 {c.extra_pass}；均沉默 {c.both_silent}",
        f"proceed 无后续 {report.no_followup}",
        f"候选主动误触发率：{rate(report.false_trigger_rate)}"
        f"（{report.false_triggers}/{report.with_outcome}）",
        f"录制主动误触发率：{rate(report.recorded_false_trigger_rate)}"
        f"（{report.recorded_false_triggers}/{report.recorded_with_outcome}）",
        "注：只回放级一门，沉默预算阶段未重算；`silent_budget` 按级一已过计。",
    ]
    if report.diffs:
        lines.append("逐条差异（录制→候选）：")
        lines.extend(
            f"  {d.round_id or '?'}: {'放行' if d.recorded else '沉默'}→"
            f"{'放行' if d.candidate else '沉默'} score={d.score:.3f}"
            f" threshold={d.threshold:.3f}"
            for d in report.diffs
        )
    return "\n".join(lines)
