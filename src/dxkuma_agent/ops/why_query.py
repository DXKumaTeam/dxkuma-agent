"""假设性查询的候选分维度渲染。"""

from __future__ import annotations


def render(rows: list[dict]) -> str:
    if not rows:
        return "没有候选。"
    lines = ["候选分维度得分（rec/imp/rel/mood → 合计）："]
    for r in rows[:10]:
        d = r["dimensions"]
        lines.append(
            f"- {r['description'][:60]} — "
            f"{d['recency']:.2f}/{d['importance']:.2f}/"
            f"{d['relevance']:.2f}/{d['mood']:.2f} → {r['total']:.2f}"
        )
    return "\n".join(lines)
