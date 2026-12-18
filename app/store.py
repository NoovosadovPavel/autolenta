"""Хранилище уже опубликованных ссылок."""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING = {"fbclid", "yclid", "gclid", "mc_cid", "mc_eid", "ref", "from"}


def normalize_link(link: str) -> str:
    """Приводит ссылку к каноническому виду, чтобы utm-метки не ломали дедупликацию."""
    link = (link or "").strip()
    if not link:
        return ""
    parts = urlsplit(link)
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(query), ""))


class SeenStore:
    """Упорядоченный набор ссылок: новые в конце, старые вытесняются по лимиту."""

    def __init__(self, links: list[str]) -> None:
        self.links: list[str] = list(dict.fromkeys(x for x in links if x))
        self._set: set[str] = set(self.links)

    def __contains__(self, link: str) -> bool:
        return link in self._set

    def __len__(self) -> int:
        return len(self.links)

    def add(self, link: str) -> None:
        if link and link not in self._set:
            self._set.add(link)
            self.links.append(link)


def load_seen(path: str) -> list[str]:
    file = Path(path)
    if not file.exists():
        return []
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get("seen", []) if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    return [str(x) for x in items if isinstance(x, str)]


def save_seen(path: str, links: list[str], limit: int) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    trimmed = links[-limit:] if limit > 0 else links
    tmp = file.with_suffix(file.suffix + ".tmp")
    tmp.write_text(
        json.dumps({"seen": trimmed}, ensure_ascii=False, indent=0),
        encoding="utf-8",
    )
    os.replace(tmp, file)
