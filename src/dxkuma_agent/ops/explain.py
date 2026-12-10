"""决策快照的人话渲染（/why）。"""

from __future__ import annotations

import json

_DRIFT_WORDS = {
    "profile": "画像",
    "skill": "技能",
    "knowledge": "知识",
    "sticker": "贴纸",
}


def _injected(payload: dict) -> str:
    parts = []
    intents = payload.get("intents") or []
    recalled = payload.get("recalled_ids") or []
    if intents:
        parts.append(f"命中未决意图 {', '.join(map(str, intents))}。")
    if recalled:
        parts.append(f"注入记忆 {', '.join(map(str, recalled))}。")
    return "".join(parts)


def explain(row: dict) -> str:
    payload = row.get("payload") or {}
    kind = row.get("kind")
    path = row.get("trigger_path") or "unknown"
    if kind == "outcome":
        addressed = payload.get("addressed") or []
        skipped = payload.get("skipped") or []
        sends = payload.get("sends", 0)
        failed = payload.get("send_failed", 0)
        parts = [f"上一回合由 {path} 触发，发出 {sends} 条。"]
        if failed:
            parts.append(f"另有 {failed} 条发送失败。")
        if addressed:
            parts.append(f"回应了：{', '.join(map(str, addressed))}。")
        if skipped:
            parts.append(f"跳过：{', '.join(map(str, skipped))}。")
        parts.append(_injected(payload))
        return "".join(parts)
    if kind == "drift_veto":
        lesson = str(payload.get("lesson"))
        what = _DRIFT_WORDS.get(lesson, lesson)
        text = (
            f"漂移守护否决{what}候选：{payload.get('name')}，"
            f"理由：{payload.get('reason') or '无'}。"
        )
        if payload.get("judge_failed"):
            text += "（判断调用失败，按否决处理。）"
        return text
    if kind == "reflection_error":
        return f"反思批处理失败：{payload.get('error')}。"
    if "verdict" not in payload:
        detail = json.dumps(payload, ensure_ascii=False, default=str)
        if len(detail) > 200:
            detail = detail[:199] + "…"
        return f"决策 {kind}（{path}）：{detail}"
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
        f"预算余量 {payload.get('budget_remaining')}。",
        _injected(payload),
    ]
    return " ".join(x for x in lines if x)
