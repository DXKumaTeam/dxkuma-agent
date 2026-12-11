"""commit_memory 负载：用户侧只落处理后的记录。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date as date_t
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
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    resolved_subjects: list[str] = field(default_factory=list)
    subject_confidences: list[float | None] = field(default_factory=list)
    event_id: str | None = None
    quotes: list[str] = field(default_factory=list)
    importance: int = 5
    sensitivity: Sensitivity = Sensitivity.NORMAL
    category: str | None = None
    mood: tuple[float, float] | None = None
    source_chat_id: str = ""


@dataclass(slots=True)
class FactEntry:
    user_id: str | None
    key: str
    value: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    resolved_subject: str | None = None
    subject_confidence: float | None = None
    speaker_id: str | None = None
    confidence: float = 1.0
    sensitivity: Sensitivity = Sensitivity.NORMAL
    category: str | None = None
    importance: int = 5


@dataclass(slots=True)
class RelationEntry:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    label: str = ""
    user_a_id: str | None = None
    user_b_id: str | None = None
    resolved_subject_a: str | None = None
    resolved_subject_b: str | None = None
    resolved_subject_a_confidence: float | None = None
    resolved_subject_b_confidence: float | None = None
    familiarity: float | None = None
    trust: float | None = None
    affinity: float | None = None
    tension: float | None = None
    knowing: bool = True
    sensitivity: Sensitivity = Sensitivity.NORMAL
    category: str | None = None
    evidence: str = ""


@dataclass(slots=True)
class AliasEntry:
    alias: str
    user_id: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(slots=True)
class KnowledgeEntry:
    chat_id: str
    trigger_keywords: list[str]
    content: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    importance: int = 5
    sensitivity: Sensitivity = Sensitivity.NORMAL
    category: str | None = None
    date: date_t | None = None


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
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    fire_at: datetime | None = None
    context_mode: bool = False


@dataclass(slots=True)
class SpeakerPolarity:
    user_id: str
    value: float


@dataclass(slots=True)
class CommitPayload:
    events: list[EventEntry] = field(default_factory=list)
    facts: list[FactEntry] = field(default_factory=list)
    relations: list[RelationEntry] = field(default_factory=list)
    knowledge: list[KnowledgeEntry] = field(default_factory=list)
    sent: list[SentEntry] = field(default_factory=list)
    actions: list[ActionEntry] = field(default_factory=list)
    intents: list[IntentEntry] = field(default_factory=list)
    aliases: list[AliasEntry] = field(default_factory=list)
    interaction_polarity: float = 0.0
    speaker_polarity: list[SpeakerPolarity] = field(default_factory=list)
    speaker_conflict: list[SpeakerPolarity] = field(default_factory=list)
    resolved_subject: str | None = None
    resolved_subject_confidence: float | None = None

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
                self.aliases,
            )
        )

    def validate(self, round_sent_ids: set[str], *, allow_empty: bool = False) -> None:
        """校验覆盖与字段；失败抛 ValueError 供工具回错。"""
        if self.is_empty() and not allow_empty:
            raise ValueError("commit 为空")
        covered = {s.message_id for s in self.sent}
        missing = round_sent_ids - covered
        if missing:
            raise ValueError(f"commit 未覆盖本轮发送：{sorted(missing)}")
        for e in self.events:
            if not e.description:
                raise ValueError("event 缺 description")
            if not e.participants and not e.resolved_subjects:
                raise ValueError("event 无参与者且回指未解析")
            if not 1 <= e.importance <= 10:
                raise ValueError("event importance 越界")
            if any(len(q) > 500 for q in e.quotes):
                raise ValueError("引用超过 500 字")
        for f in self.facts:
            if not f.key or not f.value:
                raise ValueError("fact 缺 key/value")
            if not f.user_id and not f.resolved_subject:
                raise ValueError("fact 主体回指未解析")
            if not 1 <= f.importance <= 10:
                raise ValueError("fact importance 越界")
        for r in self.relations:
            a = r.user_a_id or r.resolved_subject_a
            b = r.user_b_id or r.resolved_subject_b
            if not a or not b:
                raise ValueError("relation 主体回指未解析")
            if a == b:
                raise ValueError("relation 两端相同")
        for k in self.knowledge:
            if not k.trigger_keywords or not k.content:
                raise ValueError("knowledge 缺关键词/内容")
            if not 1 <= k.importance <= 10:
                raise ValueError("knowledge importance 越界")
        for a in self.aliases:
            if not a.alias or not a.user_id:
                raise ValueError("alias 缺 alias/user_id")

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict

        return asdict(self)
