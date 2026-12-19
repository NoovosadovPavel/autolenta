"""Загрузка и разбор RSS-лент, добыча картинки статьи."""

from __future__ import annotations

import asyncio
import calendar
import html as html_lib
import logging
import re
from dataclasses import dataclass

import feedparser
import httpx

from .media import to_jpeg
from .sources import FEEDS

log = logging.getLogger("autolenta")

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)
MAX_PER_FEED = 20
MAX_IMAGE_BYTES = 12 * 1024 * 1024

OG_PATTERNS = [
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
    r'<meta[^>]+property=["\']og:image:url["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
    r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)',
]


@dataclass(frozen=True)
class Item:
    source: str
    title: str
    summary: str
    link: str
    published_ts: float
    image: str = ""


def _entry_ts(entry: dict) -> float:
    for key in ("published_parsed", "updated_parsed"):
        struct = entry.get(key)
        if struct:
            return float(calendar.timegm(struct))
    return 0.0


def _entry_image(entry: dict) -> str:
    """Картинка из самой ленты: media:content, enclosure или link с type=image/*."""
    for key in ("media_content", "media_thumbnail"):
        for media in entry.get(key) or []:
            url = (media.get("url") or "").strip()
            if url.startswith("http"):
                return url
    enclosure = entry.get("enclosure") or {}
    if (enclosure.get("type") or "").startswith("image") and enclosure.get("href"):
        return enclosure["href"].strip()
    for link in entry.get("links") or []:
        href = (link.get("href") or "").strip()
        if (link.get("type") or "").startswith("image") and href.startswith("http"):
            return href
    return ""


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
                image=_entry_image(entry),
            )
        )
    return items


async def _og_image(client: httpx.AsyncClient, article_url: str) -> str:
    try:
        response = await client.get(article_url)
        if response.status_code != 200:
            return ""
        page = response.text
    except httpx.HTTPError:
        return ""

    for pattern in OG_PATTERNS:
        match = re.search(pattern, page, re.I)
        if match:
            url = html_lib.unescape(match.group(1).strip())
            if url.startswith("http"):
                return url
    return ""


async def _download_image(
    client: httpx.AsyncClient, url: str, referer: str
) -> bytes:
    """Скачивает картинку с Referer: часть сайтов без него отдаёт 403."""
    try:
        response = await client.get(url, headers={"Referer": referer})
    except httpx.HTTPError as e:
        log.warning("Картинка не скачалась (%s): %s", type(e).__name__, e)
        return b""

    if response.status_code != 200:
        log.warning("Картинка: HTTP %s (%s)", response.status_code, url[:80])
        return b""
    if not response.headers.get("content-type", "").startswith("image/"):
        log.warning("Картинка: не image/* (%s)", response.headers.get("content-type"))
        return b""
    if len(response.content) > MAX_IMAGE_BYTES:
        log.warning("Картинка больше %d МБ — пропускаю", MAX_IMAGE_BYTES // 1024 // 1024)
        return b""
    return response.content


async def resolve_image(client: httpx.AsyncClient, item: Item) -> bytes:
    """Готовые байты JPEG для загрузки в Telegram. Пусто — картинки нет.

    Сначала og:image со страницы (обычно уже оптимизирован), потом ссылка из ленты.
    Скачиваем сами, потому что Telegram не передаёт Referer и получает 403
    на сайтах с hotlink-защитой.
    """
    candidates: list[str] = []
    og = await _og_image(client, item.link)
    if og:
        candidates.append(og)
    if item.image and item.image not in candidates:
        candidates.append(item.image)

    for url in candidates:
        data = await _download_image(client, url, item.link)
        if data:
            return await asyncio.to_thread(to_jpeg, data)
    return b""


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
