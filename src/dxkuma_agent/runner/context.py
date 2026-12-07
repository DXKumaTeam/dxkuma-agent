"""系统提示与快照渲染（纯函数，无 IO）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from dxkuma_agent.domain import InboundEvent
from dxkuma_agent.memory.media import media_lines

DEFAULT_PERSONA = Path(__file__).parents[1] / "persona" / "default.md"


def load_persona(path: Path | None = None) -> str:
    return (path or DEFAULT_PERSONA).read_text(encoding="utf-8")


def build_system_prompt(persona: str, *, failure_note: str | None = None) -> str:
    parts = [persona.strip()]
    if failure_note:
        parts.append(f"上回合异常：{failure_note}。本回合注意收尾并 commit。")
    return "\n\n".join(parts)


def _segment(seg: dict) -> str:
    kind = seg.get("type")
    data = seg.get("data") or {}
    if kind == "text":
        return str(data.get("text", ""))
    if kind == "mention":
        return f"@{data.get('name', data.get('id', ''))}"
    if kind == "reply":
        return ""
    if kind == "image":
        return "[图片]"
    if kind == "voice":
        return "[语音]"
    if kind == "file":
        return f"[文件 {data.get('name', '')}]"
    return ""


def render_batch(events: list[InboundEvent]) -> str:
    first = events[0]
    lines = [
        f"当前时间：{datetime.now().astimezone().isoformat(timespec='minutes')}",
        f"会话：{first.chat.scope.value} {first.chat.native_id}",
        "本批消息（旧→新）：",
    ]
    for e in events:
        text = e.text or "".join(_segment(s) for s in e.segments)
        quote = f"（引用 {e.reply_to}）" if e.reply_to else ""
        lines.append(f"- {e.sender_name}({e.sender_id}){quote}: {text}")
        for media in media_lines(e.segments):
            lines.append(f"  {media}")
    return "\n".join(lines)
