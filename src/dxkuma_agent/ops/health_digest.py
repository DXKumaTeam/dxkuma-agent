"""每日健康摘要：只把阈值触发项落审计，供 /diagnose digest 回看。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from dxkuma_agent.ops.health import Signal


def digest(signals: list[Signal], now: datetime) -> dict[str, Any] | None:
    """无触发项不产摘要；有则返回按本地日期归档的触发清单。"""
    triggered = [s for s in signals if s.triggered]
    if not triggered:
        return None
    return {
        "date": now.date().isoformat(),
        "signals": [
            {
                "name": s.name,
                "value": s.value,
                "threshold": s.threshold,
                "detail": s.detail,
            }
            for s in triggered
        ],
    }


def render(rows: list) -> str:
    if not rows:
        return "还没有触发过健康摘要。"
    lines = ["最近健康摘要（仅触发项）："]
    for row in rows:
        payload = row["payload"]
        names = "、".join(
            f"{item.get('name')}={item.get('value', 0):g}"
            for item in payload.get("signals", [])
        )
        lines.append(f"- {payload.get('date', '-')}：{names}")
    return "\n".join(lines)
