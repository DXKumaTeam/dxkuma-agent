"""外部工具注册：任意 schema、按回合路径可见、超时与失败即 tool result。"""

from __future__ import annotations

import asyncio
import importlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

CONTEXTS = frozenset({"reactive", "drive_tick", "background"})


@dataclass(frozen=True, slots=True)
class ToolDef:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: ToolHandler
    contexts: frozenset[str] = field(default_factory=lambda: CONTEXTS)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}

    def register(
        self,
        *,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: ToolHandler,
        contexts: frozenset[str] | set[str] = CONTEXTS,
    ) -> None:
        if name in self._tools:
            raise ValueError(f"重复的工具名：{name}")
        if not contexts <= CONTEXTS:
            raise ValueError(f"未知上下文：{sorted(contexts - CONTEXTS)}")
        self._tools[name] = ToolDef(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler,
            contexts=frozenset(contexts),
        )

    def for_context(self, context: str) -> list[ToolDef]:
        return [t for t in self._tools.values() if context in t.contexts]

    def names(self) -> set[str]:
        return set(self._tools)


def wrap_tool(defn: ToolDef, *, timeout_seconds: float) -> Any:
    """套上超时与异常兜底；返回 SDK 工具函数。"""
    from claude_agent_sdk import tool

    def err(text: str) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": text}], "is_error": True}

    @tool(defn.name, defn.description, defn.parameters)
    async def call(args: dict[str, Any]) -> dict[str, Any]:
        try:
            async with asyncio.timeout(timeout_seconds):
                return await defn.handler(args)
        except TimeoutError:
            return err(f"{defn.name} 超时（{timeout_seconds:g}s）")
        except Exception as exc:
            return err(f"{defn.name} 失败：{type(exc).__name__}: {exc}")

    return call


def load_modules(specs: list[str], registry: ToolRegistry) -> None:
    for spec in specs:
        module = importlib.import_module(spec)
        register = getattr(module, "register", None)
        if register is None:
            raise ValueError(f"工具模块缺 register(registry)：{spec}")
        register(registry)
