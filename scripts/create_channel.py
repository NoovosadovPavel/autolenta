#!/usr/bin/env python3
"""Создание публичного канала от имени аккаунта.

  create_channel.py "Название" "Описание" @username1 @username2 ...
"""

from __future__ import annotations

import asyncio
import sys

from config import SESSION_FILE, require_env
from telethon import TelegramClient, functions
from telethon.sessions import StringSession


def client() -> TelegramClient:
    if not SESSION_FILE.exists():
        sys.exit("Нет сессии. Сначала выполните вход через scripts/tg_login.py")
    return TelegramClient(
        StringSession(SESSION_FILE.read_text().strip()),
        int(require_env("TG_API_ID")),
        require_env("TG_API_HASH"),
    )


async def create(title: str, about: str, usernames: list[str]) -> None:
    async with client() as c:
        result = await c(
            functions.channels.CreateChannelRequest(
                title=title, about=about, broadcast=True, megagroup=False
            )
        )
        channel = result.chats[0]
        print(f"Канал создан: «{channel.title}», внутренний id={channel.id}")

        for username in usernames:
            username = username.lstrip("@")
            try:
                await c(functions.channels.UpdateUsernameRequest(channel, username))
                print(f"USERNAME=@{username}")
                break
            except Exception as e:  # noqa: BLE001
                print(f"@{username}: {type(e).__name__}: {e} — пробую следующий")

        print(f"CHANNEL_ID=-100{channel.id}")


def main() -> None:
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    title, about = sys.argv[1], sys.argv[2]
    usernames = sys.argv[3:]
    asyncio.run(create(title, about, usernames))


if __name__ == "__main__":
    main()
