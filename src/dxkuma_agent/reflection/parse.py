"""反思教训的解析与校验（fail-closed，纯函数）。"""

from __future__ import annotations

import json
from dataclasses import dataclass


class LessonError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Lesson:
    kind: str
    name: str = ""
    value: str = ""
    delta: float = 0.0


def strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def parse_lessons(text: str) -> list[Lesson]:
    try:
        data = json.loads(strip_fence(text))
    except json.JSONDecodeError as exc:
        raise LessonError("不是合法 JSON") from exc
    raw = data.get("lessons") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        raise LessonError("缺少 lessons 数组")
    lessons: list[Lesson] = []
    for item in raw[:8]:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", ""))
        if kind == "profile":
            key = str(item.get("key", "")).strip()
            value = str(item.get("value", "")).strip()
            if key and value:
                lessons.append(Lesson(kind, name=key, value=value))
        elif kind == "skill":
            name = str(item.get("name", "")).strip()
            content = str(item.get("content", "")).strip()
            if name and content:
                lessons.append(Lesson(kind, name=name, value=content))
        elif kind == "offset":
            try:
                delta = float(item.get("delta", 0))
            except TypeError, ValueError:
                continue
            if delta:
                lessons.append(Lesson(kind, delta=delta))
    return lessons
