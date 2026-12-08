import asyncio

import pytest

from dxkuma_agent.runner.executor_sdk import tool_context
from dxkuma_agent.runner.state import TriggerKind
from dxkuma_agent.tools.port import CONTEXTS, ToolRegistry, load_modules, wrap_tool


def register(registry: ToolRegistry, name: str = "ext", contexts=CONTEXTS) -> None:
    async def handler(args):
        return {"content": [{"type": "text", "text": str(args.get("x", ""))}]}

    registry.register(
        name=name,
        description="d",
        parameters={"type": "object"},
        handler=handler,
        contexts=contexts,
    )


def test_context_mapping() -> None:
    assert tool_context(TriggerKind.MESSAGE) == "reactive"
    assert tool_context(TriggerKind.ENVIRONMENT) == "reactive"
    assert tool_context(TriggerKind.DRIVE) == "drive_tick"
    assert tool_context(TriggerKind.FOLLOWUP) == "drive_tick"
    assert tool_context(TriggerKind.SLOW_INTERRUPT) == "drive_tick"
    assert tool_context(TriggerKind.CALLBACK) == "background"


def test_registry_visibility_and_duplicates() -> None:
    registry = ToolRegistry()
    register(registry, "only_drive", {"drive_tick"})
    assert [t.name for t in registry.for_context("reactive")] == []
    assert [t.name for t in registry.for_context("drive_tick")] == ["only_drive"]
    with pytest.raises(ValueError, match="重复"):
        register(registry, "only_drive")
    with pytest.raises(ValueError, match="未知上下文"):
        register(registry, "bad", {"nope"})


async def test_wrap_tool_result_failure_timeout() -> None:
    registry = ToolRegistry()

    async def handler(args):
        if args.get("boom"):
            raise RuntimeError("x")
        if args.get("slow"):
            await asyncio.sleep(0.05)
        return {"content": [{"type": "text", "text": "ok"}]}

    registry.register(
        name="ext",
        description="d",
        parameters={"type": "object"},
        handler=handler,
    )
    call = wrap_tool(registry.for_context("reactive")[0], timeout_seconds=0.01)
    good = await call.handler({"x": 1})
    assert good["content"][0]["text"] == "ok"
    bad = await call.handler({"boom": True})
    assert bad["is_error"] and "RuntimeError" in bad["content"][0]["text"]
    slow = await call.handler({"slow": True})
    assert slow["is_error"] and "超时" in slow["content"][0]["text"]


def test_load_modules(tmp_path, monkeypatch) -> None:
    (tmp_path / "ext_mod.py").write_text(
        "def register(registry):\n"
        "    async def handler(args):\n"
        "        return {'content': []}\n"
        "    registry.register(name='m', description='d',"
        " parameters={'type': 'object'}, handler=handler)\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    registry = ToolRegistry()
    load_modules(["ext_mod"], registry)
    assert [t.name for t in registry.for_context("reactive")] == ["m"]
