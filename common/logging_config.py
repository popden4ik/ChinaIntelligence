"""Единая настройка логирования для приложения и адаптеров."""

import logging


def configure_logging(level: int = logging.INFO) -> None:
    """Настроить базовый формат логов приложения один раз при запуске."""
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")
