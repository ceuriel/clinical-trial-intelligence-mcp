from __future__ import annotations

import re
from collections.abc import Iterable


def compact_whitespace(text: str | None) -> str:
    if not text:
        return ''
    return re.sub(r'\s+', ' ', text).strip()


def join_unique(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if not item:
            continue
        key = item.strip()
        if not key or key.lower() in seen:
            continue
        seen.add(key.lower())
        result.append(key)
    return result


def keyword_flags(text: str, keywords: list[str]) -> bool:
    lower = (text or '').lower()
    return any(k.lower() in lower for k in keywords)
