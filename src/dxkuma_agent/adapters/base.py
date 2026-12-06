"""适配器边界：归一化事件、会话键与出站协议。"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from dxkuma_agent.adapters.capabilities import CapabilitySet


class Scope(StrEnum):
    PRIVATE = "private"
    GROUP = "group"


@dataclass(frozen=True, slots=True)
class ChatKey:
    platform: str
    scope: Scope
    native_id: str

    def __str__(self) -> str:
        return f"{self.platform}:{self.scope}:{self.native_id}"


@dataclass(slots=True)
class InboundEvent:
    message_id: str
    chat: ChatKey
    sender_id: str
    sender_name: str
    text: str
    segments: list[dict] = field(default_factory=list)
    reply_to: str | None = None
    at: float = field(default_factory=time.time)


@dataclass(frozen=True, slots=True)
class Outbound:
    chat: ChatKey
    text: str
    reply_to: str | None = None


class Adapter(Protocol):
    platform: str
    capabilities: CapabilitySet

    def parse(self, raw: object) -> InboundEvent | None: ...

    async def send(self, out: Outbound) -> str: ...
