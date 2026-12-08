"""中文相对时间表达式：确定性解析到具体日期，失败返回 None。

锚点是提交时刻（说话日），不是事件日；精度统一落到当天正午（本地时区），避免
`0 点` 与日期边界把「昨天」算成前天。只认白名单形状，不做模糊猜测。
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, time, timedelta

_DAY_WORDS = {
    "大前天": 3,
    "前天": 2,
    "昨天": 1,
    "昨日": 1,
    "今天": 0,
    "今日": 0,
}
_DAYS_AGO = re.compile(r"^(\d{1,4})\s*天前$")
_WEEKS_AGO = re.compile(r"^(\d{1,3})\s*(?:周|星期|礼拜)前$")
_WEEKDAY = re.compile(r"^(上|本|这)?\s*(?:周|星期|礼拜)([一二三四五六日天])$")
_WEEK = re.compile(r"^(上|本|这)\s*(?:周|星期|礼拜)$")
_WEEKEND = re.compile(r"^(上|本|这)\s*周末$")
_YEARS_AGO = re.compile(r"^(\d{1,2})\s*年前$")

_WEEKDAY_INDEX = {
    "一": 0,
    "二": 1,
    "三": 2,
    "四": 3,
    "五": 4,
    "六": 5,
    "日": 6,
    "天": 6,
}


def _at(day, tzinfo) -> datetime:
    return datetime.combine(day, time(12), tzinfo=tzinfo).astimezone(UTC)


def parse_relative(text: str, now: datetime | None = None) -> datetime | None:
    raw = text.strip()
    if not raw:
        return None
    now = now or datetime.now(UTC)
    local = now.astimezone()
    today = local.date()
    tz = local.tzinfo

    if raw in _DAY_WORDS:
        return _at(today - timedelta(days=_DAY_WORDS[raw]), tz)
    if m := _DAYS_AGO.match(raw):
        return _at(today - timedelta(days=int(m.group(1))), tz)
    if m := _WEEKS_AGO.match(raw):
        return _at(today - timedelta(weeks=int(m.group(1))), tz)
    if m := _YEARS_AGO.match(raw):
        return _at(today.replace(year=today.year - int(m.group(1))), tz)
    monday = today - timedelta(days=today.weekday())
    if m := _WEEKEND.match(raw):
        anchor = (
            monday - timedelta(days=1)
            if m.group(1) == "上"
            else monday + timedelta(days=6)
        )
        return _at(anchor, tz)
    if m := _WEEK.match(raw):
        anchor = monday - timedelta(weeks=1) if m.group(1) == "上" else monday
        return _at(anchor + timedelta(days=2), tz)
    if m := _WEEKDAY.match(raw):
        wd = _WEEKDAY_INDEX[m.group(2)]
        prefix = m.group(1)
        if prefix == "上":
            day = monday - timedelta(weeks=1) + timedelta(days=wd)
        elif prefix in {"本", "这"}:
            day = monday + timedelta(days=wd)
        else:
            day = today - timedelta(days=(today.weekday() - wd) % 7)
        return _at(day, tz)
    return None
