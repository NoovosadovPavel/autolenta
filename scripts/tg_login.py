#!/usr/bin/env python3
"""Двухшаговый вход в Telegram-аккаунт через Telethon.

Шаги нужны потому, что код подтверждения приходит вам в Telegram,
а я работаю без интерактивного терминала.

  tg_login.py request <+7XXXXXXXXXX>   -> отправить код
  tg_login.py confirm <код>            -> ввести код
  tg_login.py password <пароль>        -> если включена 2FA
  tg_login.py check                    -> проверить сессию
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from config import ENV_FILE, SECRETS_DIR, SESSION_FILE, STATE_FILE, ensure_secrets_dir
from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

STATE = STATE_FILE
SECRETS = SECRETS_DIR


def api_creds() -> tuple[int, str]:
    api_id = os.getenv("TG_API_ID", "").strip()
    api_hash = os.getenv("TG_API_HASH", "").strip()
    if not api_id or not api_hash:
        sys.exit(
            "Нет TG_API_ID / TG_API_HASH.\n"
            f"Возьмите их на https://my.telegram.org/apps и положите в {ENV_FILE}"
        )
    return int(api_id), api_hash


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {}


def save_state(data: dict) -> None:
    ensure_secrets_dir()
    STATE.write_text(json.dumps(data, indent=2))
    STATE.chmod(0o600)


def make_client(session_string: str = "") -> TelegramClient:
    api_id, api_hash = api_creds()
    return TelegramClient(StringSession(session_string), api_id, api_hash)


async def cmd_request(phone: str) -> None:
    client = make_client()
    await client.connect()
    try:
        sent = await client.send_code_request(phone)
    except FloodWaitError as e:
        sys.exit(f"FloodWait: подождите {e.seconds} секунд перед повтором.")
    finally:
        state = load_state()
        state.update({"phone": phone, "session": client.session.save()})
        state["phone_code_hash"] = sent.phone_code_hash
        save_state(state)
        await client.disconnect()

    print("Код отправлен.")
    print(f"Тип доставки: {type(sent.type).__name__}")
    print("Скажите мне код — я выполню шаг confirm.")


async def cmd_confirm(code: str) -> None:
    state = load_state()
    phone = state.get("phone")
    phone_hash = state.get("phone_code_hash")
    if not phone or not phone_hash:
        sys.exit("Сначала выполните: tg_login.py request <номер>")

    client = make_client(state.get("session", ""))
    await client.connect()
    try:
        await client.sign_in(phone=phone, code=code, phone_code_hash=phone_hash)
    except SessionPasswordNeededError:
        state["session"] = client.session.save()
        save_state(state)
        print("Включена 2FA. Нужен пароль: tg_login.py password <пароль>")
        await client.disconnect()
        return
    except PhoneCodeInvalidError:
        sys.exit("Неверный код. Попробуйте ещё раз.")
    except PhoneCodeExpiredError:
        sys.exit("Код истёк. Запустите request заново.")

    me = await client.get_me()
    _persist_session(client)
    print(f"Готово. Вошли как: {me.first_name} @{me.username} (id={me.id})")
    await client.disconnect()


async def cmd_password(password: str) -> None:
    state = load_state()
    client = make_client(state.get("session", ""))
    await client.connect()
    try:
        await client.sign_in(password=password)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Не удалось войти: {type(e).__name__}: {e}")

    me = await client.get_me()
    _persist_session(client)
    print(f"Готово. Вошли как: {me.first_name} @{me.username} (id={me.id})")
    await client.disconnect()


def _persist_session(client: TelegramClient) -> None:
    ensure_secrets_dir()
    Path(SESSION_FILE).write_text(client.session.save())
    Path(SESSION_FILE).chmod(0o600)
    if STATE.exists():
        STATE.unlink()


async def cmd_check() -> None:
    if not SESSION_FILE.exists():
        sys.exit("Сессии нет. Выполните вход.")
    client = make_client(SESSION_FILE.read_text().strip())
    await client.connect()
    if not await client.is_user_authorized():
        sys.exit("Сессия не авторизована. Нужен повторный вход.")
    me = await client.get_me()
    print(f"Аккаунт: {me.first_name} {me.last_name or ''} @{me.username} (id={me.id})")
    dialogs = await client.get_dialogs(limit=5)
    print(f"Диалогов доступно (выборка): {len(dialogs)}")
    await client.disconnect()


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    arg = sys.argv[2] if len(sys.argv) > 2 else ""
    handlers = {
        "request": lambda: cmd_request(arg),
        "confirm": lambda: cmd_confirm(arg),
        "password": lambda: cmd_password(arg),
        "check": cmd_check,
    }
    if cmd not in handlers:
        sys.exit(__doc__)
    asyncio.run(handlers[cmd]())


if __name__ == "__main__":
    main()
