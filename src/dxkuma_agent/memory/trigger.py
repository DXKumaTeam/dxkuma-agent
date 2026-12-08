"""关键词触发：knowledge 与 persona lore 共用。"""

from __future__ import annotations

import unicodedata


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def sanitize_query(query: str | None, limit: int = 200) -> str:
    text = unicodedata.normalize("NFKC", query or "").strip()
    return text[-limit:] if len(text) > limit else text


def match(
    entries: list[tuple[int, str, list[str]]], text: str, *, limit: int = 5
) -> list[tuple[int, str]]:
    """entries: (weight, content, keywords)，已按稳定顺序；返回 (weight, content)。"""
    body = _norm(text)
    hits: list[tuple[int, str]] = []
    for weight, content, keywords in entries:
        if any(k and _norm(k).strip() and _norm(k).strip() in body for k in keywords):
            hits.append((weight, content))
        if len(hits) >= limit:
            break
    return hits
