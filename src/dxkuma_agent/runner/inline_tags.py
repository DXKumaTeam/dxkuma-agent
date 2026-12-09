"""inline `@` 标签：core 解析，适配器注册渲染器。

语法：`@all` 裸写；带参数用冒号，如 `@user:123`、`@face:178`。
未注册标签与渲染失败（返回 None）都整体剔除，不留占位。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Segment = dict[str, Any]
TagRender = Callable[[str | None], Segment | None]

_NAME = re.compile(r"@([A-Za-z]+)(?::([A-Za-z0-9_]+))?")


@dataclass(frozen=True, slots=True)
class TagRenderer:
    usage: str
    render: TagRender


class TagRegistry:
    def __init__(self) -> None:
        self._tags: dict[str, TagRenderer] = {}

    def register(self, name: str, usage: str, render: TagRender) -> None:
        if name in self._tags:
            raise ValueError(f"重复的标签：{name}")
        self._tags[name] = TagRenderer(usage=usage, render=render)

    def hints(self) -> str:
        return "；".join(f"@{name}：{t.usage}" for name, t in self._tags.items())

    def segments(self, text: str) -> list[Segment]:
        out: list[Segment] = []
        buffer: list[str] = []

        def flush() -> None:
            if buffer:
                out.append({"type": "text", "data": {"text": "".join(buffer)}})
                buffer.clear()

        i = 0
        while i < len(text):
            if text[i] != "@":
                buffer.append(text[i])
                i += 1
                continue
            match = _NAME.match(text, i)
            if match is None or match.start() != i:
                buffer.append("@")
                i += 1
                continue
            tag = self._tags.get(match.group(1).lower())
            if tag is None:
                i = match.end()
                continue
            segment = tag.render(match.group(2))
            if segment is not None:
                flush()
                out.append(segment)
            i = match.end()
        flush()
        return out


def render_inline(text: str, registry: TagRegistry) -> list[Segment]:
    return registry.segments(text)
