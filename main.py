"""Точка входа: настройка логирования, инициализация БД и запуск GUI."""

from __future__ import annotations

import logging
import sqlite3
import sys
from logging.handlers import RotatingFileHandler
from tkinter import messagebox

import config
from database.db_manager import DatabaseManager
from database.repository import Repository
from ui.app import App

logger = logging.getLogger("main")


def setup_logging() -> None:
    """Писать журнал в logs/app.log (с ротацией) и, если есть, в консоль."""
    config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(
            config.LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
    ]
    # В сборке PyInstaller с --windowed консоли нет и sys.stderr равен None.
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        handlers=handlers,
        force=True,
    )
    for noisy in ("matplotlib", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main() -> int:
    """Запустить приложение и вернуть код завершения."""
    setup_logging()
    logger.info("Запуск приложения")
    try:
        db = DatabaseManager(config.DB_PATH)
        db.initialize()
    except (sqlite3.Error, OSError) as error:
        logger.error("Не удалось открыть базу данных", exc_info=True)
        messagebox.showerror("Ошибка базы данных", str(error))
        return 1
    try:
        App(Repository(db)).mainloop()
    finally:
        db.close()
        logger.info("Приложение закрыто")
    return 0


if __name__ == "__main__":
    sys.exit(main())
