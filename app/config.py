"""Настройки из переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    bot_token: str
    channel_id: str
    interval_seconds: int = 60
    loop_minutes: int = 350
    max_posts_per_cycle: int = 3
    max_posts_per_hour: int = 12
    state_push: bool = False
    state_file: str = "state/seen.json"
    max_seen: int = 3000


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def load_config(*, require_telegram: bool = True) -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    channel = os.getenv("CHANNEL_ID", "").strip()
    if require_telegram and (not token or not channel):
        raise SystemExit("Не заданы BOT_TOKEN и/или CHANNEL_ID в окружении.")
    return Config(
        bot_token=token,
        channel_id=channel,
        interval_seconds=_int("INTERVAL_SECONDS", 60),
        loop_minutes=_int("LOOP_MINUTES", 350),
        max_posts_per_cycle=_int("MAX_POSTS_PER_CYCLE", 3),
        max_posts_per_hour=_int("MAX_POSTS_PER_HOUR", 12),
        state_push=_bool("STATE_PUSH", False),
        state_file=os.getenv("STATE_FILE", "state/seen.json"),
        max_seen=_int("MAX_SEEN", 3000),
    )
