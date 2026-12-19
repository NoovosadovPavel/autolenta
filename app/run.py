"""Точка входа: цикл опроса лент раз в минуту и публикация новых записей."""

from __future__ import annotations

import argparse
import asyncio
import logging
import subprocess
import time
from collections import deque

import httpx

from .config import Config, load_config
from .fetch import USER_AGENT, Item, fetch_all, resolve_image
from .format import make_post
from .store import SeenStore, load_seen, normalize_link, save_seen
from .telegram import TelegramError, send_message, send_photo

log = logging.getLogger("autolenta")


class RateLimiter:
    """Не больше N публикаций в час: защита от лавины после простоя."""

    def __init__(self, per_hour: int) -> None:
        self.per_hour = per_hour
        self.stamps: deque[float] = deque()

    def allow(self) -> bool:
        if self.per_hour <= 0:
            return True
        now = time.time()
        while self.stamps and now - self.stamps[0] > 3600:
            self.stamps.popleft()
        return len(self.stamps) < self.per_hour

    def hit(self) -> None:
        self.stamps.append(time.time())


def _fresh(items: list[Item], max_age_hours: float) -> list[Item]:
    now = time.time()
    max_age = max_age_hours * 3600
    fresh: list[Item] = []
    for item in items:
        if item.published_ts <= 0 or now - item.published_ts <= max_age:
            fresh.append(item)
    return fresh


async def _publish(
    cfg: Config,
    tg: httpx.AsyncClient,
    item: Item,
    *,
    dry_run: bool,
) -> bool:
    text = make_post(item.title, item.summary)
    image = await resolve_image(tg, item)

    if dry_run:
        log.info(
            "[dry-run] %s — %s\nimage=%s байт\n%s",
            item.source,
            item.title,
            len(image),
            text,
        )
        return True

    if image:
        try:
            await send_photo(tg, cfg.bot_token, cfg.channel_id, image, text)
            log.info("Опубликовано (фото): [%s] %s", item.source, item.title)
            return True
        except TelegramError as e:
            log.warning("Фото не ушло (%s) — публикую текстом", e)

    try:
        await send_message(tg, cfg.bot_token, cfg.channel_id, text, button_url=item.link)
    except TelegramError as e:
        log.error("Не удалось опубликовать «%s»: %s", item.title, e)
        return False
    log.info("Опубликовано (текст): [%s] %s", item.source, item.title)
    return True


async def run_cycle(
    cfg: Config,
    store: SeenStore,
    tg: httpx.AsyncClient,
    *,
    dry_run: bool,
    limiter: RateLimiter | None = None,
    max_age_hours: float = 48.0,
) -> int:
    items, errors = await fetch_all()
    for err in errors:
        log.warning("Лента недоступна: %s", err)

    items = _fresh(items, max_age_hours)

    # Первый запуск: помечаем всё увиденным, публикуем только самую свежую запись.
    if len(store) == 0 and items:
        for item in items:
            store.add(normalize_link(item.link))
        log.info("Первый запуск: ленты дали %d записей, публикую самую свежую", len(items))
        await _publish(cfg, tg, items[0], dry_run=dry_run)
        if limiter:
            limiter.hit()
        return 1

    new_items: list[Item] = []
    batch_links: set[str] = set()
    for item in items:
        link = normalize_link(item.link)
        if not link or link in store or link in batch_links:
            continue
        batch_links.add(link)
        new_items.append(item)

    posted = 0
    for item in new_items:
        if posted >= cfg.max_posts_per_cycle:
            break
        if limiter and not limiter.allow():
            log.info(
                "Достигнут лимит %d постов в час — остальное в следующих циклах",
                limiter.per_hour,
            )
            break
        if await _publish(cfg, tg, item, dry_run=dry_run):
            posted += 1
            store.add(normalize_link(item.link))
            if limiter:
                limiter.hit()

    if posted:
        log.info("Цикл: опубликовано %d из %d новых", posted, len(new_items))
    return posted


async def _commit_state(state_file: str) -> None:
    """Коммитит состояние в репозиторий, чтобы падение job не потеряло дедупликацию."""

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=False
        )

    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", state_file)
    if git("diff", "--cached", "--quiet").returncode == 0:
        return
    git("commit", "-m", "chore: update seen state [skip ci]")
    git("pull", "--rebase", "--autostash")
    result = git("push")
    if result.returncode == 0:
        log.info("Состояние закоммичено в репозиторий")
    else:
        log.warning("Не удалось запушить состояние: %s", (result.stderr or "")[:200])


async def main_async(cfg: Config, *, once: bool, dry_run: bool) -> None:
    store = SeenStore(load_seen(cfg.state_file)) if not dry_run else SeenStore([])
    deadline = None if once else time.monotonic() + cfg.loop_minutes * 60
    limiter = RateLimiter(cfg.max_posts_per_hour)
    cycles = 0
    total = 0
    last_push = time.monotonic()

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as tg:
        while True:
            started = time.monotonic()
            try:
                total += await run_cycle(cfg, store, tg, dry_run=dry_run, limiter=limiter)
            except Exception:  # noqa: BLE001
                log.exception("Цикл упал с ошибкой — продолжаю")
            cycles += 1

            if not dry_run:
                save_seen(cfg.state_file, store.links, cfg.max_seen)
                if cfg.state_push and time.monotonic() - last_push >= 600:
                    try:
                        await _commit_state(cfg.state_file)
                    except Exception:  # noqa: BLE001
                        log.exception("Не удалось закоммитить состояние — продолжаю работу")
                    last_push = time.monotonic()

            if once or (deadline is not None and time.monotonic() >= deadline):
                break

            elapsed = time.monotonic() - started
            await asyncio.sleep(max(1.0, cfg.interval_seconds - elapsed))

    log.info("Завершено: циклов=%d, постов=%d, в памяти ссылок=%d", cycles, total, len(store))


def main() -> None:
    parser = argparse.ArgumentParser(description="Автолента: новости из RSS в Telegram")
    parser.add_argument("--once", action="store_true", help="выполнить один цикл и выйти")
    parser.add_argument("--dry-run", action="store_true", help="не отправлять в Telegram")
    parser.add_argument(
        "--loop-minutes", type=int, default=None, help="переопределить время работы"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    cfg = load_config(require_telegram=not args.dry_run)
    if args.loop_minutes is not None:
        cfg = Config(
            bot_token=cfg.bot_token,
            channel_id=cfg.channel_id,
            interval_seconds=cfg.interval_seconds,
            loop_minutes=args.loop_minutes,
            max_posts_per_cycle=cfg.max_posts_per_cycle,
            max_posts_per_hour=cfg.max_posts_per_hour,
            state_push=cfg.state_push,
            state_file=cfg.state_file,
            max_seen=cfg.max_seen,
        )

    try:
        asyncio.run(main_async(cfg, once=args.once, dry_run=args.dry_run))
    except KeyboardInterrupt:
        log.info("Остановлено вручную")


if __name__ == "__main__":
    main()
