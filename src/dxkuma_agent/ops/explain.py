"""决策快照的人话渲染（/why）。"""

from __future__ import annotations


def explain(row: dict) -> str:
    payload = row.get("payload") or {}
    kind = row.get("kind")
    path = row.get("trigger_path") or "unknown"
    if kind == "outcome":
        addressed = payload.get("addressed") or []
        skipped = payload.get("skipped") or []
        sends = payload.get("sends", 0)
        parts = [f"上一回合由 {path} 触发，发出 {sends} 条。"]
        if addressed:
            parts.append(f"回应了：{', '.join(map(str, addressed))}。")
        if skipped:
            parts.append(f"跳过：{', '.join(map(str, skipped))}。")
        return "".join(parts)
    verdict = payload.get("verdict", "unknown")
    affect = payload.get("affect") or {}
    score = payload.get("score")
    threshold = payload.get("threshold")
    lines = [
        f"最近一次门控：{path} / {payload.get('trigger_kind', '?')} → {verdict}。",
        (
            f"级一得分 {score}，阈值 {threshold}（offset "
            f"{payload.get('reflection_offset', 0.0)}），"
            f"解锁 {payload.get('unlock_level')}，熟悉度 {payload.get('familiarity')}。"
        ),
        (
            f"情感态 valence={affect.get('valence')} energy={affect.get('energy')} "
            f"dominance={affect.get('dominance')}。"
        ),
    ]
    return " ".join(lines)
