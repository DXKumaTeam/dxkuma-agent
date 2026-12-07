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


def render(summary: dict[str, float], caps: dict[str, int]) -> str:
    lines = ["今日各池用量（次）："]
    for pool in POOLS:
        used = int(summary.get(pool, 0))
        cap = caps.get(pool, 0)
        suffix = f" / 上限 {cap}" if cap > 0 else "（无上限）"
        lines.append(f"- {LABELS[pool]}：{used}{suffix}")
    return "\n".join(lines)
