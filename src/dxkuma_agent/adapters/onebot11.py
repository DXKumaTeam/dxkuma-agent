"""OneBot 11 出站：原生 Bot API 发送。"""

from __future__ import annotations

import base64
from typing import Any

from dxkuma_agent.adapters.capabilities import CapabilitySet
from dxkuma_agent.domain import ChatKey, Outbound, Scope
from dxkuma_agent.runner.inline_tags import TagRegistry, render_inline

CAPABILITIES = CapabilitySet(
    typing=True,
    recall=True,
    self_recall=True,
    sticker=True,
    voice=True,
    quote=True,
    profile_like=True,
    read_online_status=True,
    read_typing_status=True,
    file=True,
)


def _id(value: str) -> int | str:
    return int(value) if value.isdigit() else value


TAGS = TagRegistry()
TAGS.register("all", "全体成员", lambda _p: {"type": "at", "data": {"qq": "all"}})
TAGS.register(
    "user",
    "指定用户，写法 @user:QQ",
    lambda p: {"type": "at", "data": {"qq": _id(p)}} if p else None,
)
TAGS.register(
    "face",
    "平台表情，写法 @face:ID",
    lambda p: {"type": "face", "data": {"id": _id(p)}} if p else None,
)


async def send(bot: Any, out: Outbound) -> str:
    message: list[dict[str, Any]] = []
    if out.reply_to:
        message.append({"type": "reply", "data": {"id": out.reply_to}})
    message.extend(
        render_inline(out.text, TAGS) or [{"type": "text", "data": {"text": out.text}}]
    )
    if out.chat.scope is Scope.GROUP:
        action = "send_group_msg"
        params: dict[str, Any] = {"group_id": _id(out.chat.native_id)}
    else:
        action = "send_private_msg"
        params = {"user_id": _id(out.chat.native_id)}
    result = await bot.call_api(action, message=message, **params)
    return str(result["message_id"])


class OneBot11Sender:
    def __init__(self, bot: Any) -> None:
        self._bot = bot

    async def typing(self, chat: ChatKey) -> None:
        if chat.scope is Scope.GROUP:
            params = {"group_id": _id(chat.native_id)}
        else:
            params = {"user_id": _id(chat.native_id)}
        await self._bot.call_api("send_typing", **params)

    async def react(self, message_id: str, emoji_id: str) -> None:
        await self._bot.call_api(
            "set_msg_emoji_like",
            message_id=_id(message_id),
            emoji_id=emoji_id,
            emoji_type=1 if emoji_id.isdigit() else 2,
        )

    async def poke(self, chat: ChatKey, user_id: str) -> None:
        if chat.scope is Scope.GROUP:
            await self._bot.call_api(
                "group_poke",
                group_id=_id(chat.native_id),
                user_id=_id(user_id),
            )
        else:
            await self._bot.call_api("friend_poke", user_id=_id(user_id))

    async def delete(self, message_id: str) -> None:
        await self._bot.call_api("delete_msg", message_id=_id(message_id))

    async def like(self, user_id: str) -> None:
        await self._bot.call_api("send_like", user_id=_id(user_id), times=1)

    async def send_file(self, chat: ChatKey, text: str, *, filename: str) -> None:
        payload = "base64://" + base64.b64encode(text.encode()).decode()
        if chat.scope is Scope.GROUP:
            await self._bot.call_api(
                "upload_group_file",
                group_id=_id(chat.native_id),
                file=payload,
                name=filename,
            )
        else:
            await self._bot.call_api(
                "upload_private_file",
                user_id=_id(chat.native_id),
                file=payload,
                name=filename,
            )

    async def send(
        self, chat: ChatKey, text: str, *, reply_to: str | None = None
    ) -> str:
        return await send(self._bot, Outbound(chat, text, reply_to))

    async def send_sticker(self, chat: ChatKey, ref: str) -> str:
        message = [{"type": "image", "data": {"file": ref}}]
        if chat.scope is Scope.GROUP:
            action, params = "send_group_msg", {"group_id": _id(chat.native_id)}
        else:
            action, params = "send_private_msg", {"user_id": _id(chat.native_id)}
        result = await self._bot.call_api(action, message=message, **params)
        return str(result["message_id"])

    async def send_voice(self, chat: ChatKey, audio: bytes, *, ext: str = "mp3") -> str:
        message = [
            {
                "type": "record",
                "data": {"file": "base64://" + base64.b64encode(audio).decode()},
            }
        ]
        if chat.scope is Scope.GROUP:
            action, params = "send_group_msg", {"group_id": _id(chat.native_id)}
        else:
            action, params = "send_private_msg", {"user_id": _id(chat.native_id)}
        result = await self._bot.call_api(action, message=message, **params)
        return str(result["message_id"])
