"""模型输出的宽松标量解析（字符串布尔等）。"""

from __future__ import annotations

from typing import Any

_TRUTHY = frozenset({"true", "1", "yes"})
_FALSEY = frozenset({"", "false", "0", "no", "null", "none"})


def as_bool(value: Any, default: bool = False, *, unknown: bool = False) -> bool:
    """字符串布尔容忍；未知字符串按 `unknown`（默认当假）。"""
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUTHY:
            return True
        if text in _FALSEY:
            return False
        return unknown
    return bool(value)
