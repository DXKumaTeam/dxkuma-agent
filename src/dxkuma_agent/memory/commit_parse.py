"""commit_memory JSON → CommitPayload。"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from dxkuma_agent.coerce import as_bool
from dxkuma_agent.memory.commit import (
    ActionEntry,
    AliasEntry,
    CommitPayload,
    EventEntry,
    FactEntry,
    IntentEntry,
    KnowledgeEntry,
    RelationEntry,
    Sensitivity,
    SentEntry,
    SpeakerPolarity,
)
from dxkuma_agent.memory.relative_time import parse_relative


def _time(value: Any, now: datetime | None = None) -> datetime:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            parsed = parse_relative(value, now)
            if parsed is not None:
                return parsed
    return now or datetime.now(UTC)


def _date(value: Any) -> date | None:
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def _sens(value: Any) -> Sensitivity:
    return Sensitivity.SENSITIVE if value == "sensitive" else Sensitivity.NORMAL


def _bool(value: Any, default: bool = False) -> bool:
    return as_bool(value, default)


def _mood(value: Any) -> tuple[float, float] | None:
    if isinstance(value, list | tuple) and len(value) == 2:
        return float(value[0]), float(value[1])
    return None


def _conf(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return min(1.0, max(0.0, float(value)))
    except TypeError, ValueError:
        return None


def _subjects(
    value: Any, fallback: str | None, fallback_conf: float | None
) -> tuple[list[str], list[float | None]]:
    raw = value if isinstance(value, list) else [value] if value else []
    subjects: list[str] = []
    confs: list[float | None] = []
    for item in raw:
        if isinstance(item, dict):
            subject = item.get("user_id")
            if subject:
                subjects.append(str(subject))
                confs.append(_conf(item.get("confidence")))
        elif item:
            subjects.append(str(item))
            confs.append(None)
    if subjects:
        return subjects, confs
    if fallback:
        return [fallback], [fallback_conf]
    return [], []


def parse_payload(
    data: dict[str, Any],
    *,
    chat_id: str,
    sent_ids: dict[str, str],
    now: datetime | None = None,
) -> CommitPayload:
    """sent_ids: 本回合 message_id → content，模型只需回 id。"""
    p = CommitPayload(resolved_subject=data.get("resolved_subject"))
    p.resolved_subject_confidence = _conf(data.get("resolved_subject_confidence"))
    fallback = p.resolved_subject
    fallback_conf = p.resolved_subject_confidence
    for e in data.get("events", []):
        subjects, confs = _subjects(
            e.get("resolved_subjects") or e.get("resolved_subject"),
            fallback,
            fallback_conf,
        )
        p.events.append(
            EventEntry(
                participants=[str(x) for x in e.get("participants", [])],
                description=str(e.get("description", "")),
                occurred_at=_time(e.get("occurred_at"), now),
                resolved_subjects=subjects,
                subject_confidences=confs,
                event_id=str(e["event_id"]) if e.get("event_id") else None,
                quotes=[str(q) for q in e.get("quotes", [])],
                importance=int(e.get("importance", 5)),
                sensitivity=_sens(e.get("sensitivity")),
                category=e.get("category"),
                mood=_mood(e.get("mood")),
                source_chat_id=chat_id,
            )
        )
    for f in data.get("facts", []):
        fact_resolved = f.get("resolved_subject")
        p.facts.append(
            FactEntry(
                user_id=f.get("user_id"),
                key=str(f.get("key", "")),
                value=str(f.get("value", "")),
                resolved_subject=fact_resolved or fallback,
                subject_confidence=(
                    _conf(f.get("resolved_subject_confidence"))
                    if fact_resolved
                    else fallback_conf
                ),
                speaker_id=f.get("speaker_id"),
                confidence=float(f.get("confidence", 1.0)),
                importance=int(f.get("importance", 5)),
                sensitivity=_sens(f.get("sensitivity")),
                category=f.get("category"),
            )
        )
    for r in data.get("relations", []):
        p.relations.append(
            RelationEntry(
                label=str(r.get("label", "")),
                user_a_id=r.get("user_a_id"),
                user_b_id=r.get("user_b_id"),
                resolved_subject_a=r.get("resolved_subject_a"),
                resolved_subject_b=r.get("resolved_subject_b"),
                resolved_subject_a_confidence=_conf(
                    r.get("resolved_subject_a_confidence")
                ),
                resolved_subject_b_confidence=_conf(
                    r.get("resolved_subject_b_confidence")
                ),
                familiarity=r.get("familiarity"),
                trust=r.get("trust"),
                affinity=r.get("affinity"),
                tension=r.get("tension"),
                knowing=_bool(r.get("knowing"), True),
                sensitivity=_sens(r.get("sensitivity")),
                category=r.get("category"),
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
                category=k.get("category"),
                date=_date(k.get("date")),
            )
        )
    for s in data.get("sent", []):
        mid = str(s.get("message_id", ""))
        p.sent.append(
            SentEntry(
                message_id=mid,
                content=str(s.get("content") or sent_ids.get(mid, "")),
                chat_id=chat_id,
                sent_at=_time(s.get("sent_at"), now),
                expects_reply=_bool(s.get("expects_reply")),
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
                fire_at=_time(fire, now) if fire else None,
                context_mode=_bool(i.get("context_mode")),
            )
        )
    for a in data.get("aliases", []):
        p.aliases.append(
            AliasEntry(alias=str(a.get("alias", "")), user_id=str(a.get("user_id", "")))
        )
    p.interaction_polarity = float(data.get("interaction_polarity") or 0.0)
    for sp in data.get("speaker_polarity", []):
        p.speaker_polarity.append(
            SpeakerPolarity(str(sp.get("user_id", "")), float(sp.get("value") or 0.0))
        )
    for sc in data.get("speaker_conflict", []):
        p.speaker_conflict.append(
            SpeakerPolarity(str(sc.get("user_id", "")), float(sc.get("value") or 0.0))
        )
    return p
