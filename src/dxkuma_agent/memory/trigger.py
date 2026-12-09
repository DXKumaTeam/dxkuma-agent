"""触发注入：keyword 命中或日期临近，knowledge 与 persona lore 共用。"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from datetime import UTC, date, datetime

Entry = tuple[int, str, list[str], date | None]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def sanitize_query(query: str | None, limit: int = 200) -> str:
    text = unicodedata.normalize("NFKC", query or "").strip()
    return text[-limit:] if len(text) > limit else text


def _near(entry: date | None, today: date, window_days: int) -> bool:
    if entry is None or window_days <= 0:
        return False
    return abs((entry - today).days) <= window_days


def match(
    entries: Sequence[Entry],
    text: str,
    *,
    limit: int = 5,
    now: datetime | None = None,
    window_days: int = 0,
) -> list[tuple[int, str]]:
    """entries: (weight, content, keywords, date)，已按稳定顺序。

    返回 (weight, content)。
    """
    body = _norm(text)
    today = (now or datetime.now(UTC)).date()
    hits: list[tuple[int, str]] = []
    for weight, content, keywords, entry_date in entries:
        keyword_hit = any(
            k and _norm(k).strip() and _norm(k).strip() in body for k in keywords
        )
        if keyword_hit or _near(entry_date, today, window_days):
            hits.append((weight, content))
        if len(hits) >= limit:
            break
    return hits
