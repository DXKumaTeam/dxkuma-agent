"""commit_memory 负载：用户侧只落处理后的记录。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class Sensitivity(StrEnum):
    NORMAL = "normal"
    SENSITIVE = "sensitive"


@dataclass(slots=True)
class EventEntry:
    participants: list[str]
    description: str
    occurred_at: datetime
    quotes: list[str] = field(default_factory=list)
    importance: int = 5
    sensitivity: Sensitivity = Sensitivity.NORMAL
    mood: tuple[float, float] | None = None
    source_chat_id: str = ""


@dataclass(slots=True)
class FactEntry:
    user_id: str
    key: str
    value: str
    confidence: float = 1.0
    sensitivity: Sensitivity = Sensitivity.NORMAL


@dataclass(slots=True)
class RelationEntry:
    user_a: str
    user_b: str
    familiarity: float | None = None
    trust: float | None = None
    affinity: float | None = None
    tension: float | None = None
    knowing: bool = True
    evidence: str = ""


@dataclass(slots=True)
class KnowledgeEntry:
    chat_id: str
    trigger_keywords: list[str]
    content: str
    importance: int = 5
    sensitivity: Sensitivity = Sensitivity.NORMAL


@dataclass(slots=True)
class SentEntry:
    message_id: str
    content: str
    chat_id: str
    sent_at: datetime
    expects_reply: bool = False


@dataclass(slots=True)
class ActionEntry:
    tool_name: str
    args_digest: str
    result_digest: str


@dataclass(slots=True)
class IntentEntry:
    chat_id: str
    content: str
    fire_at: datetime | None = None
    context_mode: bool = False


@dataclass(slots=True)
class CommitPayload:
    events: list[EventEntry] = field(default_factory=list)
    facts: list[FactEntry] = field(default_factory=list)
    relations: list[RelationEntry] = field(default_factory=list)
    knowledge: list[KnowledgeEntry] = field(default_factory=list)
    sent: list[SentEntry] = field(default_factory=list)
    actions: list[ActionEntry] = field(default_factory=list)
    intents: list[IntentEntry] = field(default_factory=list)
    resolved_subject: str | None = None

    def is_empty(self) -> bool:
        return not any(
            (
                self.events,
                self.facts,
                self.relations,
                self.knowledge,
                self.sent,
                self.actions,
                self.intents,
            )
        )

    def validate(self, round_sent_ids: set[str]) -> None:
        """校验覆盖与字段；失败抛 ValueError 供工具回错。"""
        if self.is_empty():
            raise ValueError("commit 为空")
        covered = {s.message_id for s in self.sent}
        missing = round_sent_ids - covered
        if missing:
            raise ValueError(f"commit 未覆盖本轮发送：{sorted(missing)}")
        for e in self.events:
            if not e.participants or not e.description:
                raise ValueError("event 缺 participants/description")
            if not 1 <= e.importance <= 10:
                raise ValueError("event importance 越界")
            if any(len(q) > 500 for q in e.quotes):
                raise ValueError("引用超过 500 字")
        for f in self.facts:
            if not f.key or not f.value:
                raise ValueError("fact 缺 key/value")
        for r in self.relations:
            if not r.user_a or not r.user_b:
                raise ValueError("relation 缺主体")
        for k in self.knowledge:
            if not k.trigger_keywords or not k.content:
                raise ValueError("knowledge 缺关键词/内容")

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict

        return asdict(self)
