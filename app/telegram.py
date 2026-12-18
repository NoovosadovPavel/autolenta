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
    payload: dict,
    *,
    max_attempts: int = 3,
) -> dict:
    url = f"{API_BASE}/bot{token}/{method}"
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        try:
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
    """Текстовый пост (fallback, когда нет картинки).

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
    return await _call(client, token, "sendMessage", payload, max_attempts=max_attempts)


async def send_photo(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    photo_url: str,
    caption: str,
    *,
    max_attempts: int = 3,
) -> dict:
    """Пост с картинкой: фото + подпись (HTML). Ссылка в подписи кликабельна, превью нет."""
    payload = {
        "chat_id": chat_id,
        "photo": photo_url,
        "caption": caption,
        "parse_mode": "HTML",
    }
    return await _call(client, token, "sendPhoto", payload, max_attempts=max_attempts)
