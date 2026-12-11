"""副作用工具在 cancel 时仍完成（ADR-0019 #189）。"""

from __future__ import annotations

import asyncio

import pytest

from dxkuma_agent.runner.executor_sdk import SIDE_EFFECT_TOOLS, shielded


async def test_shielded_handler_finishes_after_cancel() -> None:
    started = asyncio.Event()
    finish = asyncio.Event()
    done: list[object] = []

    async def handler(args: object) -> dict[str, object]:
        started.set()
        await finish.wait()
        done.append(args)
        return {"ok": True}

    task = asyncio.create_task(shielded(handler)("x"))
    await started.wait()
    task.cancel()
    await asyncio.sleep(0)
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert done == ["x"]


async def test_shielded_handler_normal_return() -> None:
    async def handler(args: object) -> dict[str, object]:
        return {"got": args}

    assert await shielded(handler)(1) == {"got": 1}


async def test_shielded_handler_failure_still_cancels() -> None:
    started = asyncio.Event()
    finish = asyncio.Event()

    async def handler(args: object) -> dict[str, object]:
        started.set()
        await finish.wait()
        raise RuntimeError("boom")

    task = asyncio.create_task(shielded(handler)(None))
    await started.wait()
    task.cancel()
    await asyncio.sleep(0)
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_side_effect_set_covers_critical_tools() -> None:
    assert {"reply", "commit_memory", "self_recall", "edit"} <= SIDE_EFFECT_TOOLS
