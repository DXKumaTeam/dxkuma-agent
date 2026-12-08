"""假设性查询的候选分维度渲染。"""

from __future__ import annotations


def render(rows: list[dict]) -> str:
    if not rows:
        return "没有候选。"
    lines = ["候选分维度得分（rec/imp/rel/mood → 合计）："]
    for r in rows[:10]:
        d = r["dimensions"]
        lines.append(
            f"- [{r['id']}] {r['description'][:60]} — "
            f"{d['recency']:.2f}/{d['importance']:.2f}/"
            f"{d['relevance']:.2f}/{d['mood']:.2f} → {r['total']:.2f}"
        )
    return "\n".join(lines)


def render_offline(rows: list[dict]) -> str:
    if not rows:
        return "没有候选项（离线字面匹配）。"
    lines = ["无 embedding，按字面匹配的最近候选："]
    for r in rows[:10]:
        stamp = r["occurred_at"].astimezone().strftime("%m-%d %H:%M")
        lines.append(f"- [{r['id']}] {stamp} {r['description'][:60]}")
    return "\n".join(lines)
