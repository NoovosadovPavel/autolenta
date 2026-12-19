"""Подготовка картинки к загрузке в Telegram."""

from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image, UnidentifiedImageError

log = logging.getLogger("autolenta")

MAX_SIDE = 1600
QUALITY = 85


def to_jpeg(data: bytes, *, max_side: int = MAX_SIDE, quality: int = QUALITY) -> bytes:
    """Перекодирует любое изображение (webp, png, gif) в JPEG разумного размера.

    Telegram капризен к форматам и размерам, а перекодирование заодно ужимает
    картинку с 9 МБ до сотен килобайт.
    """
    try:
        with Image.open(BytesIO(data)) as img:
            img = img.convert("RGB")
            img.thumbnail((max_side, max_side))
            out = BytesIO()
            img.save(out, format="JPEG", quality=quality, optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as e:
        log.warning("Не удалось перекодировать картинку (%s) — отправляю как есть", e)
        return data
