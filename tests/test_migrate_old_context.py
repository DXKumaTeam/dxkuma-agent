from datetime import UTC, datetime

from scripts.migrate_old_context import (
    _norm,
    _strip,
    _time,
    convert_chat,
    parse_inbound,
    parse_outbound,
)

FALLBACK = datetime(2026, 7, 1, tzinfo=UTC)


def test_convert_chat() -> None:
    assert convert_chat("123.g") == "onebot12:group:123"
    assert convert_chat("456.p") == "onebot12:private:456"
    assert convert_chat("bad") is None


def test_time_parses_shanghai() -> None:
    when = _time("2026年5月8日 星期五 1时22分", FALLBACK)
    assert when.isoformat() == "2026-05-08T01:22:00+08:00"


def test_norm_collapses_width_and_space() -> None:
    assert _norm(" Ａ　b  c ") == "A b c"


def test_inbound_renders_current_placeholders() -> None:
    xml = (
        '<message sender_id="u1" sender_name="甲" time="2026年5月8日 星期五 1时22分">'
        '<reply sender_id="u2" sender_name="乙" time="2026年5月8日 星期五 1时20分">'
        '原话</reply>看<at user_id="u2">乙</at>和'
        "<image>一只猫</image><file>a.pdf</file></message>"
    )
    when, sender, body, name = parse_inbound(xml, FALLBACK, {})[0]
    assert sender == "u1" and name == "甲"
    assert when.isoformat() == "2026-05-08T01:22:00+08:00"
    assert body == "（引用 乙：原话）看@乙和[图片] 一只猫[文件 a.pdf]"


def test_batched_messages_split_into_turns() -> None:
    xml = (
        '<message sender_id="u1" sender_name="甲" time="2026年5月8日 星期五 1时22分" />'
        '<message sender_id="u2" sender_name="乙" time="2026年5月8日 星期五 1时23分">'
        "第二句 &amp; 还有</message>"
    )
    turns = parse_inbound(xml, FALLBACK, {})
    assert [(sender, body, name) for _, sender, body, name in turns] == [
        ("u1", "", "甲"),
        ("u2", "第二句 & 还有", "乙"),
    ]


def test_callback_becomes_plain_text() -> None:
    when, sender, body, _ = parse_inbound(
        '<callback time="2026年5月8日 星期五 1时22分">你还记得吗</callback>',
        FALLBACK,
        {},
    )[0]
    assert sender is None and body == "你还记得吗"
    assert when.isoformat() == "2026-05-08T01:22:00+08:00"


def test_outbound_renders_sticker_emoji_and_at() -> None:
    text = parse_outbound(
        '收到<sticker_dlx sticker_id="2" /><emoji emoji_id="76" />'
        '<at user_id="u9">丙</at>',
        {"u9": "丙"},
    )
    assert text == "收到[贴纸] 大笑[表情] 赞@丙"


def test_outbound_sticker_description_and_emoticon() -> None:
    text = parse_outbound(
        "<sticker>一只白熊</sticker><emoticon>[晚安]</emoticon><keyboard>{x}</keyboard>",
        {},
    )
    assert text == "[贴纸] 一只白熊[表情] [晚安]"


def test_broken_xml_falls_back_to_placeholders() -> None:
    text = _strip('<message>a < b <image>猫</image><sticker_dlx sticker_id="1"/>')
    assert text == "a < b [图片] 猫[贴纸] 开心"
