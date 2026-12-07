"""审计只读摘要（不进上下文）。"""

from __future__ import annotations

import json


def render(rows: list) -> str:
    if not rows:
        return "还没有审计记录。"
    lines = ["最近审计（只读）："]
    for r in rows:
        payload = json.dumps(r["payload"], ensure_ascii=False, default=str)
        if len(payload) > 120:
            payload = payload[:119] + "…"
        stamp = r["ts"].astimezone().strftime("%m-%d %H:%M:%S")
        lines.append(f"- {stamp} {r['kind']} {payload}")
    return "\n".join(lines)
