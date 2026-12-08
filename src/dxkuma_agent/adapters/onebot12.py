"""OneBot 12 事件归一（all4one 之后的形状）。"""

from __future__ import annotations

import time
from typing import Any

from dxkuma_agent.domain import (
    ChatKey,
    EnvironmentSignal,
    InboundEvent,
    MediaRef,
    Scope,
)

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


MEDIA_KINDS = {
    "image": ("image", "image/png"),
    "record": ("audio", "audio/amr"),
    "video": ("video", "video/mp4"),
}


def _media(segments: list[dict[str, Any]]) -> list[MediaRef]:
    refs = []
    for seg in segments:
        pair = MEDIA_KINDS.get(seg.get("type", ""))
        if pair is None:
            continue
        data = seg.get("data") or {}
        url = data.get("url") or data.get("file")
        raw_b64 = data.get("base64")
        if url or raw_b64:
            refs.append(
                MediaRef(
                    kind=pair[0],
                    mime_type=str(data.get("mime_type") or pair[1]),
                    url=str(url) if url else None,
                    data_base64=str(raw_b64) if raw_b64 else None,
                )
            )
    return refs


def is_bot(raw: dict[str, Any]) -> bool:
    """适配器能判就上报；OB11 多数实现没有该字段，缺省按真人源。"""
    sender = raw.get("sender") or {}
    return bool(sender.get("is_bot", raw.get("is_bot", False)))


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
        media=_media(segments),
        reply_to=reply_to,
        at=float(raw.get("time") or time.time()),
        is_bot=is_bot(raw),
    )


def environment_signal(raw: dict[str, Any], self_id: str) -> EnvironmentSignal | None:
    """notice → 旁观环境信号；戳本人走 reactive，不在此返回。"""
    group_id = raw.get("group_id")
    actor = raw.get("user_id")
    if not actor:
        return None
    if group_id:
        chat = ChatKey(PLATFORM, Scope.GROUP, str(group_id))
    else:
        chat = ChatKey(PLATFORM, Scope.PRIVATE, str(actor))
    notice = raw.get("notice_type")
    data = raw.get("data") or raw
    if notice == "notify" and data.get("sub_type") == "poke":
        if str(data.get("target_id")) == self_id:
            return None
        return EnvironmentSignal(
            chat, str(actor), "poke", text="[戳一戳]", is_bot=is_bot(raw)
        )
    if notice == "group_msg_emoji_like":
        return EnvironmentSignal(
            chat, str(actor), "reaction", text="[表情回应]", is_bot=is_bot(raw)
        )
    return None
