"""SDK 回合执行器：MCP 工具、刹车钩子、Stop commit 闸、墙钟中断。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Protocol

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookMatcher,
    create_sdk_mcp_server,
    tool,
)

from dxkuma_agent.domain import ChatKey, InboundEvent
from dxkuma_agent.memory.commit_parse import parse_payload
from dxkuma_agent.runner.context import build_system_prompt, load_persona, render_batch
from dxkuma_agent.runner.state import LAYER2_ALLOWED, Round
from dxkuma_agent.runner.transaction import RoundTransaction

MCP_SERVER = "agent"


class ReplySender(Protocol):
    async def send(
        self, chat: ChatKey, text: str, *, reply_to: str | None = None
    ) -> str: ...


class SdkRoundExecutor:
    def __init__(
        self,
        sender_for: Any,
        *,
        cc_bin: str,
        model: str | None,
        wall_seconds: float,
        max_turns: int,
        persona_path: Path | None = None,
        sandbox: dict[str, Any] | None = None,
    ) -> None:
        self._sender_for = sender_for
        self._cc_bin = cc_bin
        self._model = model
        self._wall = wall_seconds
        self._max_turns = max_turns
        self._persona = load_persona(persona_path)
        self._sandbox = sandbox

    async def execute(
        self,
        round: Round,
        events: list[InboundEvent],
        tx: RoundTransaction,
        note: str | None = None,
    ) -> None:
        sender: ReplySender = self._sender_for(events[0].transport)
        sent_ids: dict[str, str] = {}
        dirty = False
        stop_blocks = 0

        def ok(text: str) -> dict[str, Any]:
            return {"content": [{"type": "text", "text": text}]}

        def fail(text: str) -> dict[str, Any]:
            return {
                "content": [{"type": "text", "text": text}],
                "is_error": True,
            }

        @tool(
            "reply",
            "发一条 QQ 消息；可不发。引用某条消息时填 quote_message_id。",
            {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "quote_message_id": {"type": "string"},
                    "expects_reply": {"type": "boolean"},
                },
                "required": ["text"],
            },
        )
        async def reply(args: dict[str, Any]) -> dict[str, Any]:
            nonlocal dirty
            text = str(args.get("text", "")).strip()
            if not text:
                return fail("text 为空")
            key = await tx.send(
                text, expects_reply=bool(args.get("expects_reply", False))
            )
            try:
                message_id = await sender.send(
                    events[0].chat,
                    text,
                    reply_to=args.get("quote_message_id"),
                )
            except Exception as exc:
                await tx.send_failed(key)
                return fail(f"发送失败：{type(exc).__name__}: {exc}")
            await tx.sent(key, message_id)
            sent_ids[message_id] = text
            dirty = True
            return ok(f"已发送，message_id={message_id}")

        @tool(
            "commit_memory",
            "回合结束前必须调用。sent 必须覆盖本回合全部 message_id。",
            {
                "type": "object",
                "properties": {
                    "events": {"type": "array", "items": {"type": "object"}},
                    "facts": {"type": "array", "items": {"type": "object"}},
                    "relations": {"type": "array", "items": {"type": "object"}},
                    "knowledge": {"type": "array", "items": {"type": "object"}},
                    "sent": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "message_id": {"type": "string"},
                                "content": {"type": "string"},
                                "expects_reply": {"type": "boolean"},
                            },
                            "required": ["message_id"],
                        },
                    },
                    "actions": {"type": "array", "items": {"type": "object"}},
                    "intents": {"type": "array", "items": {"type": "object"}},
                    "resolved_subject": {"type": ["string", "null"]},
                },
            },
        )
        async def commit_memory(args: dict[str, Any]) -> dict[str, Any]:
            nonlocal dirty
            try:
                payload = parse_payload(args, chat_id=round.chat_id, sent_ids=sent_ids)
                await tx.commit(payload)
            except ValueError as exc:
                return fail(str(exc))
            dirty = False
            return ok("commit 成功")

        counter = round.counter
        brake_layer2 = {"denied": 0}

        async def pre_tool(data: dict[str, Any], tool_use_id: str | None, ctx: Any):
            name = str(data.get("tool_name", ""))
            level = counter.on_assistant_turn([name])
            if counter.layer2_active and name not in LAYER2_ALLOWED:
                brake_layer2["denied"] += 1
                return {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "只剩 reply/commit，请收尾",
                    }
                }
            if level == 1:
                return {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": (
                            "已进行多轮。复杂工作请委托，尽快 reply 或 commit 收尾。"
                        ),
                    }
                }
            return {}

        async def stop(data: dict[str, Any], tool_use_id: str | None, ctx: Any):
            nonlocal stop_blocks
            if dirty and stop_blocks < 2:
                stop_blocks += 1
                return {
                    "decision": "block",
                    "reason": "发送后还没 commit，请先调用 commit_memory",
                }
            if dirty:
                await tx.degrade("no_commit")
            return {}

        server = create_sdk_mcp_server(MCP_SERVER, tools=[reply, commit_memory])
        options = ClaudeAgentOptions(
            cli_path=self._cc_bin,
            setting_sources=[],
            system_prompt=build_system_prompt(self._persona, failure_note=note),
            tools=[],
            allowed_tools=[
                f"mcp__{MCP_SERVER}__reply",
                f"mcp__{MCP_SERVER}__commit_memory",
            ],
            mcp_servers={MCP_SERVER: server},
            permission_mode="auto",
            model=self._model,
            max_turns=self._max_turns,
            extra_args={"permission-prompts": "none"},
            hooks={
                "PreToolUse": [HookMatcher(hooks=[pre_tool])],
                "Stop": [HookMatcher(hooks=[stop])],
            },
            sandbox=self._sandbox,
        )

        timed_out = False
        async with ClaudeSDKClient(options=options) as client:
            await client.query(render_batch(events))
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self._wall
            stream = client.receive_response()
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    await client.interrupt()
                    timed_out = True
                    await self._drain(stream)
                    break
                try:
                    await asyncio.wait_for(anext(stream), remaining)
                except TimeoutError:
                    await client.interrupt()
                    timed_out = True
                    await self._drain(stream)
                    break
                except StopAsyncIteration:
                    break
        if timed_out:
            await tx.degrade("wall_clock")
        if dirty:
            await tx.degrade("no_commit")

    @staticmethod
    async def _drain(stream: Any) -> None:
        with_timeout = 10
        try:
            async with asyncio.timeout(with_timeout):
                async for _ in stream:
                    pass
        except TimeoutError:
            pass
