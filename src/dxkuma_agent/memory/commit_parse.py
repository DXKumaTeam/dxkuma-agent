"""commit_memory JSON → CommitPayload。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from dxkuma_agent.memory.commit import (
    ActionEntry,
    CommitPayload,
    EventEntry,
    FactEntry,
    IntentEntry,
    KnowledgeEntry,
    RelationEntry,
    Sensitivity,
    SentEntry,
)


def _time(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    return datetime.now(UTC)


def _sens(value: Any) -> Sensitivity:
    return Sensitivity.SENSITIVE if value == "sensitive" else Sensitivity.NORMAL


def _mood(value: Any) -> tuple[float, float] | None:
    if isinstance(value, list | tuple) and len(value) == 2:
        return float(value[0]), float(value[1])
    return None


def parse_payload(
    data: dict[str, Any], *, chat_id: str, sent_ids: dict[str, str]
) -> CommitPayload:
    """sent_ids: 本回合 message_id → content，模型只需回 id。"""
    p = CommitPayload(resolved_subject=data.get("resolved_subject"))
    for e in data.get("events", []):
        p.events.append(
            EventEntry(
                participants=[str(x) for x in e.get("participants", [])],
                description=str(e.get("description", "")),
                occurred_at=_time(e.get("occurred_at")),
                quotes=[str(q) for q in e.get("quotes", [])],
                importance=int(e.get("importance", 5)),
                sensitivity=_sens(e.get("sensitivity")),
                mood=_mood(e.get("mood")),
                source_chat_id=chat_id,
            )
        )
    for f in data.get("facts", []):
        p.facts.append(
            FactEntry(
                user_id=str(f.get("user_id", "")),
                key=str(f.get("key", "")),
                value=str(f.get("value", "")),
                confidence=float(f.get("confidence", 1.0)),
                sensitivity=_sens(f.get("sensitivity")),
            )
        )
    for r in data.get("relations", []):
        p.relations.append(
            RelationEntry(
                user_a=str(r.get("user_a", "")),
                user_b=str(r.get("user_b", "")),
                familiarity=r.get("familiarity"),
                trust=r.get("trust"),
                affinity=r.get("affinity"),
                tension=r.get("tension"),
                knowing=bool(r.get("knowing", True)),
                evidence=str(r.get("evidence", "")),
            )
        )
    for k in data.get("knowledge", []):
        p.knowledge.append(
            KnowledgeEntry(
                chat_id=chat_id,
                trigger_keywords=[str(x) for x in k.get("trigger_keywords", [])],
                content=str(k.get("content", "")),
                importance=int(k.get("importance", 5)),
                sensitivity=_sens(k.get("sensitivity")),
            )
        )
    for s in data.get("sent", []):
        mid = str(s.get("message_id", ""))
        p.sent.append(
            SentEntry(
                message_id=mid,
                content=str(s.get("content") or sent_ids.get(mid, "")),
                chat_id=chat_id,
                sent_at=_time(s.get("sent_at")),
                expects_reply=bool(s.get("expects_reply", False)),
            )
        )
    for a in data.get("actions", []):
        p.actions.append(
            ActionEntry(
                tool_name=str(a.get("tool_name", "")),
                args_digest=str(a.get("args_digest", "")),
                result_digest=str(a.get("result_digest", "")),
            )
        )
    for i in data.get("intents", []):
        fire = i.get("fire_at")
        p.intents.append(
            IntentEntry(
                chat_id=chat_id,
                content=str(i.get("content", "")),
                fire_at=_time(fire) if fire else None,
                context_mode=bool(i.get("context_mode", False)),
            )
        )
    return p
