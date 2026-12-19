"""Отправка сообщений через Bot API."""

from __future__ import annotations

import asyncio

import httpx

API_BASE = "https://api.telegram.org"


class TelegramError(RuntimeError):
    pass


async def _call(
    client: httpx.AsyncClient,
    token: str,
    method: str,
    *,
    payload: dict | None = None,
    files: dict | None = None,
    max_attempts: int = 3,
) -> dict:
    url = f"{API_BASE}/bot{token}/{method}"
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        try:
            if files:
                response = await client.post(url, data=payload, files=files)
            else:
                response = await client.post(url, json=payload)
        except httpx.HTTPError as e:
            last_error = f"{type(e).__name__}: {e}"
            await asyncio.sleep(2**attempt)
            continue

        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code == 200 and data.get("ok"):
            return data["result"]

        description = data.get("description") or response.text[:200]
        last_error = f"HTTP {response.status_code}: {description}"

        if response.status_code == 429:
            retry_after = int(data.get("parameters", {}).get("retry_after", 5))
            await asyncio.sleep(retry_after + 1)
            continue
        if response.status_code >= 500 and attempt < max_attempts:
            await asyncio.sleep(2**attempt)
            continue
        if response.status_code == 400:
            break

    raise TelegramError(f"{method}: {last_error}")


async def send_message(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    text: str,
    *,
    button_url: str | None = None,
    max_attempts: int = 3,
) -> dict:
    """Текстовый пост (fallback, когда картинки нет).

    Превью ссылки отключено, чтобы не дублировать заголовок; ссылка на статью —
    кнопкой под постом.
    """
    payload: dict = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if button_url:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": "Читать далее", "url": button_url}]]
        }
    return await _call(client, token, "sendMessage", payload=payload, max_attempts=max_attempts)


async def send_photo(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    photo: bytes,
    caption: str,
    *,
    max_attempts: int = 3,
) -> dict:
    """Пост с картинкой: загружаем файл напрямую (multipart), а не ссылкой.

    Загрузка файлом обходит hotlink-защиту сайтов: Telegram не умеет передавать
    Referer и на таких картинках получает 403.
    """
    payload = {
        "chat_id": chat_id,
        "caption": caption,
        "parse_mode": "HTML",
    }
    files = {"photo": ("photo.jpg", photo, "image/jpeg")}
    return await _call(
        client,
        token,
        "sendPhoto",
        payload=payload,
        files=files,
        max_attempts=max_attempts,
    )
