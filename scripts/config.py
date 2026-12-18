#!/usr/bin/env python3
"""Единая точка доступа к секретам проекта.

Секреты лежат вне папки проекта, потому что проект на NTFS (fuseblk),
где chmod не работает и файлы остаются доступными на запись всем.
Домашний раздел — нормальная ФС, там права 600 реально применяются.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

SECRETS_DIR = Path(
    os.getenv("TG_SECRETS_DIR", Path.home() / ".config" / "opencode" / "tg-news")
)
ENV_FILE = SECRETS_DIR / ".env"
SESSION_FILE = SECRETS_DIR / "userbot.session"
STATE_FILE = SECRETS_DIR / "login_state.json"

load_dotenv(ENV_FILE)


def ensure_secrets_dir() -> Path:
    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
    SECRETS_DIR.chmod(0o700)
    return SECRETS_DIR


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(
            f"Не задан {name}. Положите его в {ENV_FILE}"
        )
    return value
