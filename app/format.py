"""Формирование HTML-текста поста для Telegram."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def strip_html(text: str) -> str:
    """Убирает теги из описания RSS и схлопывает пробелы."""
    if not text:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(text)
        parser.close()
        return " ".join("".join(parser.parts).split())
    except Exception:  # noqa: BLE001
        return " ".join(re.sub(r"<[^>]+>", " ", text).split())


def escape(text: str) -> str:
    return html.escape(text, quote=False)


def make_post(
    title: str,
    summary: str,
    link: str,
    source: str,
    max_summary: int = 280,
) -> str:
    title = strip_html(title)
    summary = strip_html(summary)
    if len(summary) > max_summary:
        summary = summary[:max_summary].rsplit(" ", 1)[0].rstrip(",.;:—- ") + "…"

    lines = [f"<b>{escape(title)}</b>"]
    if summary:
        lines += ["", escape(summary)]
    lines += [
        "",
        f'<a href="{html.escape(link, quote=True)}">Источник: {escape(source)}</a>',
    ]
    return "\n".join(lines)
