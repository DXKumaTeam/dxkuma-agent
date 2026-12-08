from datetime import UTC, datetime

from dxkuma_agent.memory.relative_time import parse_relative

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)  # 周三


def day(text: str):
    parsed = parse_relative(text, NOW)
    assert parsed is not None, text
    return parsed.astimezone().date()


def test_absolute_day_words() -> None:
    assert day("今天") == NOW.astimezone().date()
    assert day("昨日").toordinal() == NOW.astimezone().date().toordinal() - 1
    assert day("大前天").toordinal() == NOW.astimezone().date().toordinal() - 3
    assert day("3天前").toordinal() == NOW.astimezone().date().toordinal() - 3


def test_weeks() -> None:
    assert day("上周三").toordinal() == NOW.astimezone().date().toordinal() - 7
    assert day("上周一").toordinal() == NOW.astimezone().date().toordinal() - 9
    assert day("本周一").toordinal() == NOW.astimezone().date().toordinal() - 2
    assert day("周五").toordinal() == NOW.astimezone().date().toordinal() - 5
    assert day("周三") == NOW.astimezone().date()
    assert day("2周前").toordinal() == NOW.astimezone().date().toordinal() - 14
    assert day("上周末").toordinal() == NOW.astimezone().date().toordinal() - 3


def test_years_and_noon() -> None:
    parsed = parse_relative("1年前", NOW)
    assert parsed is not None
    assert parsed.astimezone().year == 2025
    assert parsed.astimezone().hour == 12


def test_bad_values() -> None:
    for text in ("", " ", "明年", "上周八", "x", "3月前"):
        assert parse_relative(text, NOW) is None
