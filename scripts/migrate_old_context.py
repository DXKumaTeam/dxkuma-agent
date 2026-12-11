"""把旧 langgraph context 库的对话历史迁进当前实现的 archive/sent/alias。

旧库只保留 LangGraph checkpoint（消息 XML）和一格 store 画像；本脚本只迁对话历史，
不迁画像事实。XML 一律转成当前文本/占位格式，不把旧格式带进新库。

用法：
    OLD_PG_DSN=postgresql://... DXKUMA_PG_DSN=postgresql://... \
        uv run python scripts/migrate_old_context.py [--apply|--dry-run]

目标 DSN 写 postgresql:// 即可，脚本会自动换成 asyncpg 驱动。
默认 dry-run。幂等：archive/sent 用旧消息 id 派生 uuid5，冲突跳过；alias upsert。
目标库须先 `alembic upgrade head`。occurred_at 保留原始时间，created_at 取迁移时刻；
迁入行带 hold_version 钉住回收，会话活跃后才按保留期过期（ADR-0036）。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import re
import sys
import unicodedata
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import asyncpg
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from dxkuma_agent.config import SETTINGS
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import alias as alias_t
from dxkuma_agent.storage.tables import archive as archive_t
from dxkuma_agent.storage.tables import archive_hold as hold_t
from dxkuma_agent.storage.tables import sent as sent_t

OLD_DSN = "postgresql://postgres:postgres@localhost/dxkuma_oldctx"
PLATFORM = "onebot12"
BATCH = 500

STICKER_MEANING = {
    "0": "微笑",
    "1": "开心",
    "2": "大笑",
    "3": "失落",
    "4": "害羞",
    "5": "无语",
    "6": "哭泣",
    "7": "兴奋",
    "8": "生气",
    "9": "吐舌",
}

EMOJI_MEANING = {
    "0": "惊讶",
    "1": "撇嘴",
    "2": "色",
    "3": "发呆",
    "4": "得意",
    "5": "流泪",
    "6": "害羞",
    "7": "闭嘴",
    "8": "睡",
    "9": "大哭",
    "10": "尴尬",
    "11": "发怒",
    "12": "调皮",
    "13": "呲牙",
    "14": "微笑",
    "15": "难过",
    "16": "酷",
    "18": "抓狂",
    "19": "吐",
    "20": "偷笑",
    "21": "可爱",
    "22": "白眼",
    "23": "傲慢",
    "24": "饥饿",
    "25": "困",
    "26": "惊恐",
    "27": "流汗",
    "28": "憨笑",
    "29": "悠闲",
    "30": "奋斗",
    "31": "咒骂",
    "32": "疑问",
    "33": "嘘",
    "34": "晕",
    "35": "折磨",
    "36": "衰",
    "37": "骷髅",
    "38": "敲打",
    "39": "再见",
    "41": "发抖",
    "42": "爱情",
    "43": "跳跳",
    "46": "猪头",
    "49": "拥抱",
    "53": "蛋糕",
    "56": "刀",
    "59": "便便",
    "60": "咖啡",
    "63": "玫瑰",
    "64": "凋谢",
    "66": "爱心",
    "67": "心碎",
    "74": "太阳",
    "75": "月亮",
    "76": "赞",
    "77": "踩",
    "78": "握手",
    "79": "胜利",
    "85": "飞吻",
    "86": "怄火",
    "89": "西瓜",
    "96": "冷汗",
    "97": "擦汗",
    "98": "抠鼻",
    "99": "鼓掌",
    "100": "糗大了",
    "101": "坏笑",
    "102": "左哼哼",
    "103": "右哼哼",
    "104": "哈欠",
    "105": "鄙视",
    "106": "委屈",
    "107": "快哭了",
    "108": "阴险",
    "109": "左亲亲",
    "110": "吓",
    "111": "可怜",
    "112": "菜刀",
    "114": "篮球",
    "116": "示爱",
    "118": "抱拳",
    "119": "勾引",
    "120": "拳头",
    "121": "差劲",
    "122": "爱你",
    "123": "NO",
    "124": "OK",
    "125": "转圈",
    "129": "挥手",
    "137": "鞭炮",
    "144": "喝彩",
    "146": "爆筋",
    "147": "棒棒糖",
    "169": "手枪",
    "171": "茶",
    "172": "眨眼睛",
    "173": "泪奔",
    "174": "无奈",
    "175": "卖萌",
    "176": "小纠结",
    "177": "喷血",
    "178": "斜眼笑",
    "179": "doge",
    "180": "惊喜",
    "181": "骚扰",
    "182": "笑哭",
    "183": "我最美",
    "185": "羊驼",
    "187": "幽灵",
    "201": "点赞",
    "203": "托脸",
    "212": "托腮",
    "214": "啵啵",
    "219": "蹭一蹭",
    "222": "抱抱",
    "227": "拍手",
    "232": "佛系",
    "240": "喷脸",
    "243": "甩头",
    "246": "加油抱抱",
    "262": "脑阔疼",
    "263": "沧桑",
    "264": "捂脸",
    "265": "辣眼睛",
    "266": "哦哟",
    "267": "头秃",
    "268": "问号脸",
    "269": "暗中观察",
    "270": "emm",
    "271": "吃瓜",
    "272": "呵呵哒",
    "273": "我酸了",
    "277": "汪汪",
    "278": "汗",
    "281": "无眼笑",
    "282": "敬礼",
    "283": "狂笑",
    "284": "面无表情",
    "285": "摸鱼",
    "286": "魔鬼笑",
    "287": "哦",
    "289": "睁眼",
    "290": "敲开心",
    "293": "摸锦鲤",
    "294": "期待",
    "295": "拿到红包",
    "297": "拜谢",
    "298": "元宝",
    "299": "牛啊",
    "300": "胖三斤",
    "302": "左拜年",
    "303": "右拜年",
    "305": "右亲亲",
    "306": "牛气冲天",
    "307": "喵喵",
    "311": "打call",
    "312": "变形",
    "314": "仔细分析",
    "315": "加油",
    "317": "菜汪",
    "318": "崇拜",
    "319": "比心",
    "320": "庆祝",
    "322": "拒绝",
    "323": "嫌弃",
    "324": "吃糖",
    "325": "惊吓",
    "326": "生气",
    "332": "举牌牌",
    "333": "烟花",
    "334": "虎虎生威",
    "336": "豹富",
    "337": "花朵脸",
    "338": "我想开了",
    "339": "舔屏",
    "341": "打招呼",
    "342": "酸Q",
    "343": "我方了",
    "344": "大怨种",
    "345": "红包多多",
    "346": "你真棒棒",
    "347": "大展宏兔",
    "349": "坚强",
    "350": "贴贴",
    "351": "敲敲",
    "352": "咦",
    "353": "拜托",
    "354": "尊嘟假嘟",
    "355": "耶",
    "356": "666",
    "357": "裂开",
}

TIME_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日 星期. (\d{1,2})时(\d{2})分")
TZ = ZoneInfo("Asia/Shanghai")

TAG_TEXT = {
    "image": "图片",
    "sticker": "贴纸",
    "video": "视频",
    "record": "语音",
    "emoji": "表情",
    "emoticon": "表情",
    "markdown": "markdown",
    "json": "json",
    "dice": "骰子",
    "rps": "猜拳",
    "transfer": "转账",
    "share_file": "分享文件",
}


def _content_text(content: Any) -> str:
    if isinstance(content, list):
        return " ".join(
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content)


def _strip(content: str) -> str:
    """XML 解析失败时的兜底：把已知标签换成当前占位，再剥标签。"""
    content = html.unescape(content)
    content = re.sub(
        r"<sticker_dlx[^>]*?(?:sticker_id|id)=\"([^\"]*)\"[^>]*/?>",
        lambda m: f"[贴纸] {STICKER_MEANING.get(m.group(1), m.group(1))}",
        content,
    )
    content = re.sub(
        r"<emoji[^>]*?(?:emoji_id|id)=\"([^\"]*)\"[^>]*/?>",
        lambda m: f"[表情] {EMOJI_MEANING.get(m.group(1), m.group(1))}",
        content,
    )
    content = re.sub(r"<at_all[^>]*/?>", "@全体成员", content)
    content = re.sub(
        r"<at[^>]*?user_id=\"([^\"]*)\"[^>]*>([^<]*)</at>",
        lambda m: "@" + (m.group(2) or m.group(1)),
        content,
    )
    for tag, label in TAG_TEXT.items():
        content = re.sub(
            rf"<{tag}[^>]*>([^<]*)</{tag}>",
            lambda m, lb=label: f"[{lb}] {m.group(1)}".strip(),
            content,
        )
    content = re.sub(
        r"<file[^>]*>([^<]*)</file>",
        lambda m: f"[文件 {m.group(1)}]" if m.group(1) else "[文件]",
        content,
    )
    content = re.sub(r"<reply[^>]*>", "", content).replace("</reply>", "")
    content = re.sub(r"<[^>]+>", "", content)
    return html.unescape(content).strip()


def _uid(*parts: str) -> str:
    return uuid.uuid5(uuid.NAMESPACE_OID, "|".join(parts)).hex


def _norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def _time(value: str | None, fallback: datetime) -> datetime:
    if value:
        match = TIME_RE.search(value)
        if match:
            year, month, day, hour, minute = map(int, match.groups())
            return datetime(year, month, day, hour, minute, tzinfo=TZ)
    return fallback


def _xml(content: str) -> ElementTree.Element | None:
    try:
        return ElementTree.fromstring(f"<root>{content}</root>")
    except ElementTree.ParseError:
        return None


def _inline(node: ElementTree.Element, names: dict[str, str]) -> str:
    """用户消息子段 → 当前文本格式；reply/quote 递归。"""
    parts = [node.text or ""]
    for child in node:
        tag = child.tag
        text_value = (child.text or "").strip()
        if tag in {"message", "reply", "quote"}:
            sender = (
                child.get("sender")
                or child.get("sender_name")
                or child.get("sender_id")
                or "未知"
            )
            parts.append(f"（引用 {sender}：{_inline(child, names)}）")
        elif tag == "sticker_dlx":
            sid = child.get("sticker_id") or child.get("id") or ""
            parts.append(f"[贴纸] {STICKER_MEANING.get(sid, sid)}".strip())
        elif tag == "sticker":
            parts.append(f"[贴纸] {text_value}".strip() if text_value else "[贴纸]")
        elif tag == "emoji":
            sid = child.get("emoji_id") or child.get("id") or ""
            parts.append(f"[表情] {EMOJI_MEANING.get(sid, sid)}".strip())
        elif tag == "emoticon":
            parts.append(f"[表情] {text_value}".strip() if text_value else "[表情]")
        elif tag == "at":
            uid = child.get("user_id") or child.get("id") or ""
            parts.append("@" + (child.text or names.get(uid) or uid))
        elif tag == "at_all":
            parts.append("@全体成员")
        elif tag == "poke":
            parts.append(f"[戳一戳] {child.text or ''}".strip())
        elif tag == "image":
            parts.append(f"[图片] {text_value}".strip())
        elif tag == "video":
            parts.append(f"[视频] {text_value}".strip())
        elif tag == "record":
            parts.append(f"[语音] {text_value}".strip())
        elif tag == "file":
            parts.append(f"[文件 {text_value}]" if text_value else "[文件]")
        elif tag == "forward":
            inner = " ".join(
                f"〔{m.get('sender_name') or m.get('sender_id') or '未知'}："
                f"{_inline(m, names)}〕"
                for m in child
            )
            parts.append(f"[合并转发] {inner}".strip())
        elif tag == "keyboard":
            pass
        elif tag in {"markdown", "json", "dice", "rps", "transfer", "share_file"}:
            parts.append(f"[{tag}] {text_value}".strip())
        elif text_value:
            parts.append(text_value)
        parts.append(child.tail or "")
    return "".join(parts)


def parse_inbound(
    content: str, fallback: datetime, names: dict[str, str]
) -> list[tuple[datetime, str | None, str, str | None]]:
    """一条 HumanMessage（可含多条 <message>）→ 逐条的 (时间, sender, 文本, 名字)。"""
    root = _xml(content)
    if root is None or not len(root):
        match = re.search(r"<(?:message|callback)[^>]*time=\"([^\"]*)\"[^>]*>", content)
        sender = re.search(r"sender_id=\"([^\"]*)\"", content)
        name = re.search(r"sender_name=\"([^\"]*)\"", content)
        return [
            (
                _time(match.group(1) if match else None, fallback),
                sender.group(1) if sender else None,
                _strip(content),
                name.group(1) if name else None,
            )
        ]
    nodes = [node for node in root if node.tag in {"message", "callback"}]
    if not nodes:
        return [(fallback, None, _strip(content), None)]
    return [
        (
            _time(node.get("time"), fallback),
            node.get("sender_id"),
            html.unescape(_inline(node, names)).strip(),
            node.get("sender_name"),
        )
        for node in nodes
    ]


def parse_outbound(content: str, names: dict[str, str]) -> str:
    root = _xml(content)
    if root is None:
        return _strip(content)
    parts = [root.text or ""]
    for child in root:
        if child.tag in {"sticker_dlx", "sticker"}:
            sid = child.get("sticker_id") or child.get("id") or ""
            text_value = (child.text or "").strip()
            if text_value:
                parts.append(f"[贴纸] {text_value}")
            else:
                parts.append(f"[贴纸] {STICKER_MEANING.get(sid, sid)}".strip())
        elif child.tag == "emoji":
            eid = child.get("emoji_id") or child.get("id") or ""
            parts.append(f"[表情] {EMOJI_MEANING.get(eid, eid)}".strip())
        elif child.tag == "emoticon":
            parts.append(f"[表情] {(child.text or '').strip()}".strip())
        elif child.tag == "at":
            uid = child.get("user_id") or child.get("id") or ""
            parts.append("@" + (child.text or names.get(uid) or uid))
        elif child.tag == "at_all":
            parts.append("@全体成员")
        elif child.tag == "keyboard":
            pass
        elif child.text:
            parts.append(child.text)
        parts.append(child.tail or "")
    return html.unescape("".join(parts)).strip()


names_cache: dict[str, str] = {}


def convert_chat(thread_id: str) -> str | None:
    try:
        native, kind = thread_id.rsplit(".", 1)
    except ValueError:
        return None
    if kind not in {"g", "p"} or not native:
        return None
    scope = "group" if kind == "g" else "private"
    return f"{PLATFORM}:{scope}:{native}"


async def iter_messages(conn: asyncpg.Connection):
    query = """
        select b.thread_id, b.blob, min((c.checkpoint->>'ts')::timestamptz) as ts
        from checkpoint_blobs b
        join checkpoints c
          on c.thread_id = b.thread_id and c.checkpoint_ns = b.checkpoint_ns
         and (c.checkpoint->'channel_versions'->>'messages') = b.version
        where b.channel = 'messages' and b.type = 'msgpack'
        group by b.thread_id, b.version, b.blob
        order by 3
    """
    async with conn.transaction():
        cursor = conn.cursor(query, prefetch=200)
        async for thread_id, blob, ts in cursor:
            yield thread_id, bytes(blob), ts


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="真正写库；默认只统计")
    parser.add_argument("--source", default=OLD_DSN)
    parser.add_argument("--target", default=SETTINGS.pg_dsn)
    parser.add_argument("--since", help="ISO 时间，只迁此后的消息")
    parser.add_argument("--until", help="ISO 时间，只迁此前的消息")
    args = parser.parse_args()

    if not args.target.startswith("postgresql"):
        print("目标必须是 PostgreSQL", file=sys.stderr)
        return 2
    if args.target.startswith("postgresql://"):
        args.target = "postgresql+asyncpg://" + args.target.removeprefix(
            "postgresql://"
        )
    since = datetime.fromisoformat(args.since).astimezone(UTC) if args.since else None
    until = datetime.fromisoformat(args.until).astimezone(UTC) if args.until else None

    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    ser = JsonPlusSerializer()
    rows: list[dict[str, Any]] = []
    sent_rows: list[dict[str, Any]] = []
    aliases: dict[tuple[str, str, str], str] = {}
    holds: dict[str, str] = {}
    stats = defaultdict(int)
    seen: set[str] = set()
    inserted_at = datetime.now(UTC)

    conn = await asyncpg.connect(args.source)
    try:
        async for thread_id, blob, ts in iter_messages(conn):
            chat_id = convert_chat(thread_id)
            if chat_id is None:
                stats["bad_thread"] += 1
                continue
            try:
                messages = ser.loads_typed(("msgpack", blob))
            except Exception:
                stats["bad_blob"] += 1
                continue
            if not isinstance(messages, list):
                continue
            for index, message in enumerate(messages):
                if isinstance(message, dict):
                    role = message.get("role")
                    if role not in {"user", "assistant"}:
                        continue
                    content = _content_text(message.get("content") or "")
                    is_summary = (message.get("additional_kwargs") or {}).get(
                        "lc_source"
                    ) == "summarization"
                    msg_id = message.get("id")
                else:
                    kind = type(message).__name__
                    if kind not in {"HumanMessage", "AIMessage"}:
                        continue
                    role = "user" if kind == "HumanMessage" else "assistant"
                    content = _content_text(message.content)
                    is_summary = (
                        message.additional_kwargs.get("lc_source") == "summarization"
                    )
                    msg_id = message.id
                if is_summary or content.startswith("以下是截至目前的对话摘要"):
                    stats["summary"] += 1
                    continue
                old_id = str(
                    msg_id
                    or hashlib.sha1(
                        f"{thread_id}|{ts}|{index}|{content}".encode()
                    ).hexdigest()
                )
                if old_id in seen:
                    continue
                seen.add(old_id)
                if role == "user":
                    turns = parse_inbound(content, ts, names_cache)
                else:
                    turns = [(ts, None, parse_outbound(content, names_cache), None)]
                for sub, (when, sender, body, sender_name) in enumerate(turns):
                    if role == "user" and sender and sender_name:
                        alias = _norm(sender_name)
                        if alias:
                            names_cache[sender] = alias
                        if alias and alias != sender and len(alias) <= 128:
                            aliases[(chat_id, alias, sender)] = sender
                    if not body:
                        stats["empty"] += 1
                        continue
                    if (since and when < since) or (until and when > until):
                        continue
                    rows.append(
                        {
                            "id": _uid("oldctx", thread_id, old_id, str(sub)),
                            "chat_id": chat_id,
                            "role": role,
                            "sender_id": sender,
                            "content": body,
                            "occurred_at": when,
                            "round_id": None,
                            "kind": "turn",
                            "seq": 0,
                            "embedded": False,
                            "embed_model": "",
                            "hold_version": holds.setdefault(
                                chat_id, _uid("oldctx-hold", chat_id)
                            ),
                            "created_at": inserted_at,
                        }
                    )
                    stats[role] += 1
                    if role == "assistant":
                        sent_rows.append(
                            {
                                "key": _uid("oldctx-sent", thread_id, old_id, str(sub)),
                                "round_id": "migrate",
                                "chat_id": chat_id,
                                "message_id": None,
                                "content": body,
                                "expects_reply": False,
                                "quote_message_id": None,
                                "recalled": False,
                                "edit_count": 0,
                                "created_at": inserted_at,
                            }
                        )
    finally:
        await conn.close()

    print(dict(stats), "aliases", len(aliases), "holds", len(holds))

    if not args.apply:
        return 0

    async def write() -> None:
        db = Database(args.target)
        try:
            async with db.session() as s:
                if not (
                    await s.execute(
                        text(
                            "select to_regclass('archive') is not null"
                            " and to_regclass('archive_hold') is not null"
                        )
                    )
                ).scalar():
                    raise SystemExit("目标库未迁移（缺 archive/archive_hold 表）")
                versions: dict[str, str] = {}
                for chat_id, token in holds.items():
                    fresh = (
                        await s.execute(
                            pg_insert(hold_t)
                            .values(
                                chat_id=chat_id,
                                version=token,
                                updated_at=inserted_at,
                            )
                            .on_conflict_do_nothing(index_elements=["chat_id"])
                            .returning(hold_t.c.version)
                        )
                    ).first()
                    versions[chat_id] = (
                        fresh[0]
                        if fresh
                        else (
                            await s.execute(
                                select(hold_t.c.version).where(
                                    hold_t.c.chat_id == chat_id
                                )
                            )
                        ).scalar_one()
                    )
                for row in rows:
                    row["hold_version"] = versions[row["chat_id"]]
                for start in range(0, len(rows), BATCH):
                    batch = rows[start : start + BATCH]
                    await s.execute(
                        pg_insert(archive_t)
                        .values(batch)
                        .on_conflict_do_nothing(index_elements=["id"])
                    )
                for start in range(0, len(sent_rows), BATCH):
                    batch = sent_rows[start : start + BATCH]
                    await s.execute(
                        pg_insert(sent_t)
                        .values(batch)
                        .on_conflict_do_nothing(index_elements=["key"])
                    )
                for (chat_id, alias, user_id), _ in aliases.items():
                    await s.execute(
                        pg_insert(alias_t)
                        .values(
                            id=_uid("oldctx-alias", chat_id, alias),
                            chat_id=chat_id,
                            scope="chat",
                            scope_id=chat_id,
                            alias=alias,
                            user_id=user_id,
                            round_id="migrate",
                        )
                        .on_conflict_do_update(
                            index_elements=["scope", "scope_id", "alias"],
                            set_={"user_id": user_id, "round_id": "migrate"},
                        )
                    )
        finally:
            await db.dispose()

    await write()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
