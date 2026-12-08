"""成本摘要渲染。"""

from __future__ import annotations

from dxkuma_agent.storage.cost import POOLS

LABELS = {
    "reply": "回复",
    "proactive": "主动",
    "reflection": "反思",
    "multimodal": "多模态",
    "embedding": "向量",
    "delegate": "委托",
}


def render(
    summary: dict[str, float],
    caps: dict[str, int],
    month: dict[str, float] | None = None,
    tokens: dict[str, int] | None = None,
) -> str:
    tokens = tokens or {}
    lines = ["今日各池用量（次 / tokens）："]
    for pool in POOLS:
        used = int(summary.get(pool, 0))
        cap = caps.get(pool, 0)
        suffix = f" / 上限 {cap}" if cap > 0 else "（无上限）"
        lines.append(
            f"- {LABELS[pool]}：{used} / {int(tokens.get(pool, 0))} tokens{suffix}"
        )
    if month is not None:
        lines.append("近 30 天各池用量（次）：")
        for pool in POOLS:
            lines.append(f"- {LABELS[pool]}：{int(month.get(pool, 0))}")
    return "\n".join(lines)
