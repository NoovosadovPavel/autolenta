"""Проверенные русскоязычные RSS-ленты об автомобилях."""

from __future__ import annotations

FEEDS: list[tuple[str, str]] = [
    ("110km.ru", "https://110km.ru/rss/"),
    ("naavtotrasse.ru", "https://naavtotrasse.ru/feed"),
    ("5koleso.ru", "https://5koleso.ru/feed/"),
    ("Kolesa.ru", "https://www.kolesa.ru/export/rss.xml"),
    ("Газета.Ru", "https://www.gazeta.ru/export/rss/auto.xml"),
    ("Auto.Mail.ru", "https://auto.mail.ru/rss/"),
    ("News.Mail.ru", "https://news.mail.ru/rss/auto/"),
]

# Записи старше этого возраста не публикуем.
MAX_AGE_HOURS = 48
