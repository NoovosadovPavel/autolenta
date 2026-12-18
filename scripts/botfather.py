#!/usr/bin/env python3
"""Создание бота через @BotFather от имени вашего аккаунта.

  botfather.py create "Имя бота" @username_bot
  botfather.py token @username_bot      -> запросить токен заново
  botfather.py list                     -> список ваших ботов

Требует рабочую сессию: scripts/tg_login.py check
"""

from __future__ import annotations

import asyncio
import re
import sys

from config import SESSION_FILE, require_env
from telethon import TelegramClient
from telethon.sessions import StringSession

BOTFATHER = "BotFather"
TOKEN_RE = re.compile(r"\b(\d{8,10}:[A-Za-z0-9_-]{35})\b")


def client() -> TelegramClient:
    if not SESSION_FILE.exists():
        sys.exit("Нет сессии. Сначала выполните вход через scripts/tg_login.py")
    return TelegramClient(
        StringSession(SESSION_FILE.read_text().strip()),
        int(require_env("TG_API_ID")),
        require_env("TG_API_HASH"),
    )


def _candidates(username: str) -> list[str]:
    """Варианты username: как есть, с суффиксами, с годом."""
    stem = username.lstrip("@").lower()
    for tail in ("_bot", "bot"):
        if stem.endswith(tail):
            stem = stem[: -len(tail)]
            break
    stem = stem.rstrip("_")
    out: list[str] = []
    for candidate in (
        f"{stem}_bot",
        f"{stem}bot",
        f"{stem}_news_bot",
        f"{stem}_feed_bot",
        f"{stem}2026_bot",
    ):
        candidate = candidate[:32]
        if candidate not in out:
            out.append(candidate)
    return out


async def create(name: str, username: str) -> None:
    candidates = _candidates(username)
    async with client() as c, c.conversation(BOTFATHER, timeout=90) as conv:
        await conv.send_message("/cancel")
        try:
            await conv.get_response(timeout=5)
        except TimeoutError:
            pass

        await conv.send_message("/newbot")
        reply = await conv.get_response()
        if "name" not in reply.raw_text.lower():
            print(f"BotFather: {reply.raw_text}")

        await conv.send_message(name)
        reply = await conv.get_response()
        if "username" not in reply.raw_text.lower():
            print(f"Имя не принято: {reply.raw_text}")
            return

        for attempt, candidate in enumerate(candidates, 1):
            await conv.send_message(candidate)
            reply = await conv.get_response()
            text = reply.raw_text
            match = TOKEN_RE.search(text)
            if match:
                print(f"Бот создан: @{candidate}")
                print(f"TOKEN={match.group(1)}")
                return

            low = text.lower()
            if "already taken" in low or "invalid" in low:
                print(f"@{candidate} занят или невалиден, пробую следующий…")
                continue

            print(f"Неожиданный ответ BotFather (попытка {attempt}):\n{text}")
            return

        print("Не удалось подобрать свободный username. Варианты:")
        print("\n".join(f"  @{c}" for c in candidates))


async def token(username: str) -> None:
    username = username.lstrip("@")
    async with client() as c, c.conversation(BOTFATHER, timeout=60) as conv:
        await conv.send_message("/token")
        reply = await conv.get_response()
        if "choose a bot" in reply.raw_text.lower():
            buttons = [
                b.text
                for row in (reply.buttons or [])
                for b in row
            ]
            if username not in [b.lstrip("@") for b in buttons]:
                print(f"Бот @{username} не найден. Доступны: {buttons}")
                return
            await reply.click(username)
            reply = await conv.get_response()

        match = TOKEN_RE.search(reply.raw_text)
        if match:
            print(f"TOKEN={match.group(1)}")
        else:
            print(reply.raw_text)


async def list_bots() -> None:
    async with client() as c, c.conversation(BOTFATHER, timeout=60) as conv:
        await conv.send_message("/mybots")
        reply = await conv.get_response()
        buttons = [b.text for row in (reply.buttons or []) for b in row]
        print("Ваши боты:")
        for b in buttons:
            print(f"  {b}")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "create" and len(sys.argv) >= 4:
        asyncio.run(create(sys.argv[2], sys.argv[3]))
    elif cmd == "token" and len(sys.argv) >= 3:
        asyncio.run(token(sys.argv[2]))
    elif cmd == "list":
        asyncio.run(list_bots())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
