#!/usr/bin/env python3
"""Каналы: список, ID, добавление бота админом.

  channel_admin.py list                          -> каналы/группы, где вы админ
  channel_admin.py id @channel                   -> ID канала
  channel_admin.py add-bot @channel @my_bot      -> добавить бота админом с правом постить

Требует рабочую сессию: scripts/tg_login.py check
"""

from __future__ import annotations

import asyncio
import sys

from config import SESSION_FILE, require_env
from telethon import TelegramClient
from telethon.errors import UserBotError
from telethon.sessions import StringSession
from telethon.tl.functions.channels import EditAdminRequest, InviteToChannelRequest
from telethon.tl.types import Channel, ChatAdminRights


def client() -> TelegramClient:
    if not SESSION_FILE.exists():
        sys.exit("Нет сессии. Сначала выполните вход через scripts/tg_login.py")
    return TelegramClient(
        StringSession(SESSION_FILE.read_text().strip()),
        int(require_env("TG_API_ID")),
        require_env("TG_API_HASH"),
    )


async def list_chats() -> None:
    async with client() as c:
        print(f"{'ID':<18} {'Тип':<8} {'Роль':<10} Название")
        async for d in c.iter_dialogs():
            ent = d.entity
            if not isinstance(ent, Channel):
                continue
            kind = "канал" if ent.broadcast else "группа"
            if ent.creator:
                role = "владелец"
            elif getattr(ent, "admin_rights", None):
                role = "админ"
            else:
                role = "участник"
            print(f"{ent.id:<18} {kind:<8} {role:<10} {d.name}")


async def channel_id(target: str) -> None:
    async with client() as c:
        ent = await c.get_entity(target)
        print(f"Название: {getattr(ent, 'title', None)}")
        print(f"ID: {ent.id}")
        print(f"Для Bot API: -100{ent.id}")
        username = getattr(ent, "username", None)
        if username:
            print(f"Username: @{username}")


async def add_bot(target: str, bot_username: str) -> None:
    bot_username = bot_username.lstrip("@")
    async with client() as c:
        channel = await c.get_entity(target)
        bot = await c.get_entity(bot_username)

        try:
            await c(InviteToChannelRequest(channel, [bot]))
            print(f"Бот @{bot_username} добавлен в «{channel.title}»")
        except UserBotError:
            # канал-вещание: бота нельзя «пригласить», он добавляется сразу админом
            pass
        except Exception as e:
            if "already" in str(e).lower():
                print("Бот уже в канале, обновляю права.")
            else:
                raise

        rights = ChatAdminRights(
            post_messages=True,
            edit_messages=True,
            delete_messages=True,
            pin_messages=True,
            invite_users=False,
            change_info=False,
            ban_users=False,
            add_admins=False,
            manage_call=False,
            anonymous=False,
            other=False,
            manage_topics=False,
            post_stories=False,
            edit_stories=False,
            delete_stories=False,
        )
        await c(EditAdminRequest(channel, bot, rights, rank="news"))
        print("Права выданы: постинг, правка, удаление, закрепление.")
        print(f"CHANNEL_ID=-100{channel.id}")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "list":
        asyncio.run(list_chats())
    elif cmd == "id" and len(sys.argv) >= 3:
        asyncio.run(channel_id(sys.argv[2]))
    elif cmd == "add-bot" and len(sys.argv) >= 4:
        asyncio.run(add_bot(sys.argv[2], sys.argv[3]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
