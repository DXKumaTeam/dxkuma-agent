"""OneBot 12 事件归一（all4one 之后的形状）。"""

from __future__ import annotations

import time
from typing import Any

from dxkuma_agent.adapters.base import ChatKey, InboundEvent, Scope

PLATFORM = "onebot12"

# 入站渲染表：未登记的段丢弃（ADR-0030）。
SEGMENT_TEXT: dict[str, str] = {
    "text": "",
    "mention": "@{name}",
    "face": "[表情]",
    "image": "[图片]",
    "voice": "[语音]",
    "file": "[文件]",
}


def _segment_text(seg: dict[str, Any]) -> str:
    kind = seg.get("type", "")
    if kind not in SEGMENT_TEXT:
        return ""
    data = seg.get("data") or {}
    if kind == "text":
        return str(data.get("text", ""))
    return SEGMENT_TEXT[kind].format(name=data.get("name", data.get("id", "")))


def normalize(raw: dict[str, Any]) -> InboundEvent | None:
    detail = raw.get("detail_type")
    if detail == "group":
        scope, native = Scope.GROUP, raw.get("group_id")
    elif detail == "private":
        scope, native = Scope.PRIVATE, raw.get("user_id")
    else:
        return None
    message_id = raw.get("message_id")
    sender_id = raw.get("user_id")
    if not native or not message_id or not sender_id:
        return None
    segments = raw.get("message") or []
    reply_to = next(
        (
            str(data["id"])
            for seg in segments
            if (data := (seg.get("data") or {})).get("id") is not None
            and seg.get("type") == "reply"
        ),
        None,
    )
    return InboundEvent(
        message_id=str(message_id),
        chat=ChatKey(PLATFORM, scope, str(native)),
        sender_id=str(sender_id),
        sender_name=str((raw.get("sender") or {}).get("nickname", "")),
        text="".join(_segment_text(seg) for seg in segments),
        segments=list(segments),
        reply_to=reply_to,
        at=float(raw.get("time") or time.time()),
    )
