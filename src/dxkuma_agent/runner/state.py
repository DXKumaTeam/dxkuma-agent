"""回合状态与刹车计数。"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum


class TriggerKind(StrEnum):
    MESSAGE = "message"
    DRIVE = "drive"
    CALLBACK = "callback"
    ENVIRONMENT = "environment"
    FOLLOWUP = "followup"
    SLOW_INTERRUPT = "slow_interrupt"


class RoundState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    BRAKED = "braked"
    COMMITTED = "committed"
    ARCHIVED = "archived"
    FAILED = "failed"


# 发送、派发、记账、检索类工具不计实质轮。
EXEMPT_TOOLS = frozenset(
    {
        "reply",
        "react",
        "poke",
        "send",
        "send_sticker",
        "send_voice",
        "send_file",
        "send_typing",
        "self_recall",
        "edit",
        "like_profile",
        "delegate_task",
        "cancel_delegate_task",
        "commit_memory",
        "tool_search",
    }
)

# 第二层只许这几个。
LAYER2_ALLOWED = frozenset(
    {
        "reply",
        "react",
        "poke",
        "send_sticker",
        "send_voice",
        "commit_memory",
        "self_recall",
        "edit",
        "like_profile",
    }
)


@dataclass(slots=True)
class BrakeCounter:
    """实质轮计数；分层返回 0/1/2。"""

    layer1: int = 6
    layer2: int = 10
    substantive_turns: int = 0
    layer1_emitted: bool = False
    layer2_active: bool = False

    def on_assistant_turn(self, tool_names: Iterable[str]) -> int:
        names = set(tool_names)
        if names and names <= EXEMPT_TOOLS:
            return 2 if self.layer2_active else 0
        self.substantive_turns += 1
        if self.substantive_turns >= self.layer2:
            self.layer2_active = True
            return 2
        if self.substantive_turns >= self.layer1 and not self.layer1_emitted:
            self.layer1_emitted = True
            return 1
        return 0

    def allows(self, tool_name: str) -> bool:
        return not self.layer2_active or tool_name in LAYER2_ALLOWED


@dataclass(slots=True)
class Round:
    chat_id: str
    trigger: TriggerKind
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: RoundState = RoundState.QUEUED
    counter: BrakeCounter = field(default_factory=BrakeCounter)
    sends: int = 0
    tokens: int = 0
    input_tokens: int = 0
    cache_read: int = 0
    cache_creation: int = 0
    committed: bool = False
    braked: bool = False
    degraded: bool = False
    created_at: float = field(default_factory=time.time)
    deadline: float | None = None

    def start(self, wall_seconds: float) -> None:
        self.state = RoundState.RUNNING
        self.deadline = time.time() + wall_seconds

    def expired(self) -> bool:
        return self.deadline is not None and time.time() >= self.deadline
