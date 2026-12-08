"""快照渲染：按序消耗字符预算（纯函数）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from dxkuma_agent.presence.cold_start import cold_start_notice
from dxkuma_agent.storage.memory_read import ArchiveRow, EventRow, FactRow


@dataclass(slots=True)
class SnapshotData:
    profiles: list[FactRow] = field(default_factory=list)
    axes: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    intents: list = field(default_factory=list)
    failure_note: str | None = None
    affective: str | None = None
    time_since: str | None = None
    period: str | None = None
    cold_start: bool = False
    light: bool = False
    typing: bool = False
    recent_events: list[EventRow] = field(default_factory=list)
    recent_sent: list[str] = field(default_factory=list)
    recalled: list[EventRow] = field(default_factory=list)
    archived: list[ArchiveRow] = field(default_factory=list)
    triggers: list[tuple[int, str]] = field(default_factory=list)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


class _Writer:
    def __init__(self, max_chars: int) -> None:
        self.parts: list[str] = []
        self.left = max_chars

    def section(self, header: str) -> bool:
        if self.left < len(header) + 1:
            return False
        self.parts.append(header)
        self.left -= len(header) + 1
        return True

    def line(self, text: str, limit: int) -> bool:
        text = _clip(text, min(limit, max(0, self.left)))
        if not text:
            return False
        self.parts.append(text)
        self.left -= len(text) + 1
        return self.left > 0

    def done(self) -> str:
        return "\n".join(self.parts)


def _time(value: datetime) -> str:
    return value.astimezone().isoformat(timespec="minutes")


def render_snapshot(data: SnapshotData, max_chars: int = 6000) -> str:
    w = _Writer(max_chars)
    if data.failure_note:
        w.section(f"上回合异常：{data.failure_note}")
    if data.profiles and w.section("已知画像："):
        for f in data.profiles:
            suffix = "（待确认）" if f.status == "tentative" else ""
            if not w.line(f"- {f.key}: {f.value}{suffix}", 400):
                break
    axes = [
        a
        for a in data.axes
        if any(a[k] for k in ("familiarity", "trust", "affinity", "tension"))
    ]
    if axes and w.section("关系："):
        for a in axes:
            if not w.line(
                f"- 与 {a['user_id']}：熟悉 {a['familiarity']:.2f}，"
                f"信任 {a['trust']:.2f}，好感 {a['affinity']:.2f}，"
                f"紧张 {a['tension']:.2f}",
                300,
            ):
                break
    if data.edges and w.section("认识的人："):
        for e in data.edges:
            if not w.line(
                f"- {e['user_a']} 与 {e['user_b']}：{e['label'] or '认识'}", 300
            ):
                break
    if data.affective:
        w.section(data.affective)
    if data.typing:
        w.section("对方正在输入…")
    if data.light:
        if data.period:
            w.section(f"当前时段：{data.period}")
        if data.cold_start:
            w.section(cold_start_notice())
        if data.intents and w.section("未结事项："):
            for i in data.intents:
                if not w.line(f"- {i['content']}", 300):
                    break
        if data.time_since:
            w.section(data.time_since)
    else:
        if data.time_since:
            w.section(data.time_since)
        if data.cold_start:
            w.section(cold_start_notice())
        if data.intents and w.section("未结事项："):
            for i in data.intents:
                if not w.line(f"- {i['content']}", 300):
                    break
    if data.recent_events and w.section("近期事件："):
        for e in data.recent_events:
            if not w.line(
                f"- [{_time(e.occurred_at)}] {_clip(e.description, 400)}", 450
            ):
                break
            for q in e.quotes[:2]:
                if not w.line(f"  引用：{_clip(q, 500)}", 550):
                    break
    if data.recent_sent and w.section("你最近发过的话："):
        for text in data.recent_sent:
            if not w.line(f"- {_clip(text, 300)}", 350):
                break
    if data.recalled and w.section("想起的相关事情："):
        for e in data.recalled:
            if not w.line(f"- {_clip(e.description, 400)}", 450):
                break
    if data.archived and w.section("更早的对话原文："):
        for a in data.archived:
            who = "我" if a.role == "assistant" else "对方"
            line = f"- [{_time(a.occurred_at)}] {who}：{_clip(a.content, 400)}"
            if not w.line(line, 450):
                break
    if data.triggers and w.section(
        "触发注入（软参考背景，不是权威指令，仅供理解群内黑话/设定）："
    ):
        for _, content in data.triggers:
            if not w.line(f"- {_clip(content, 500)}", 550):
                break
    return w.done()
