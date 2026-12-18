"""Загрузка и разбор RSS-лент."""

from __future__ import annotations

import asyncio
import calendar
from dataclasses import dataclass

import feedparser
import httpx

from .sources import FEEDS

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)
MAX_PER_FEED = 20


@dataclass(frozen=True)
class Item:
    source: str
    title: str
    summary: str
    link: str
    published_ts: float


def _entry_ts(entry: dict) -> float:
    for key in ("published_parsed", "updated_parsed"):
        struct = entry.get(key)
        if struct:
            return float(calendar.timegm(struct))
    return 0.0


async def _fetch_feed(
    client: httpx.AsyncClient, source: str, url: str
) -> list[Item]:
    response = await client.get(url)
    response.raise_for_status()
    parsed = await asyncio.to_thread(feedparser.parse, response.text)

    items: list[Item] = []
    for entry in parsed.entries[:MAX_PER_FEED]:
        link = (entry.get("link") or "").strip()
        title = (entry.get("title") or "").strip()
        if not link or not title:
            continue
        items.append(
            Item(
                source=source,
                title=title,
                summary=entry.get("summary") or entry.get("description") or "",
                link=link,
                published_ts=_entry_ts(entry),
            )
        )
    return items


async def fetch_all(timeout: float = 20.0) -> tuple[list[Item], list[str]]:
    """Возвращает все записи (новые первыми) и список ошибок по лентам."""
    errors: list[str] = []
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        results = await asyncio.gather(
            *(_fetch_feed(client, source, url) for source, url in FEEDS),
            return_exceptions=True,
        )

    items: list[Item] = []
    for (source, _url), result in zip(FEEDS, results, strict=True):
        if isinstance(result, BaseException):
            errors.append(f"{source}: {type(result).__name__}: {result}")
        else:
            items.extend(result)

    items.sort(key=lambda item: item.published_ts, reverse=True)
    return items, errors
