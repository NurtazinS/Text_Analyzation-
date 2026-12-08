"""Инициализация SQLite: подключение, схема таблиц и начальные данные."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import sqlite3
from pathlib import Path

import config

logger = logging.getLogger(__name__)

PBKDF2_ITERATIONS = 100_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('admin', 'analyst')),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS analyses (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    source_name       TEXT    NOT NULL,
    raw_text          TEXT    NOT NULL,
    word_count        INTEGER NOT NULL,
    unique_words      INTEGER NOT NULL,
    char_count        INTEGER NOT NULL,
    sentence_count    INTEGER NOT NULL,
    water_percent     REAL    NOT NULL,
    readability_score REAL    NOT NULL,
    sentiment_label   TEXT    NOT NULL,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS word_frequencies (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id   INTEGER NOT NULL REFERENCES analyses (id) ON DELETE CASCADE,
    word          TEXT    NOT NULL,
    count         INTEGER NOT NULL,
    relative_freq REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS hashtags (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL REFERENCES analyses (id) ON DELETE CASCADE,
    tag         TEXT    NOT NULL,
    count       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stop_words (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    word     TEXT NOT NULL UNIQUE,
    language TEXT NOT NULL CHECK (language IN ('ru', 'en'))
);

CREATE INDEX IF NOT EXISTS idx_analyses_user ON analyses (user_id);
CREATE INDEX IF NOT EXISTS idx_frequencies_analysis ON word_frequencies (analysis_id);
CREATE INDEX IF NOT EXISTS idx_hashtags_analysis ON hashtags (analysis_id);
"""

DEFAULT_USERS = (
    ("admin", "admin123", "admin"),
    ("student", "student123", "analyst"),
)

DEFAULT_STOP_WORDS = {
    "ru": (
        "и в во не что на я с со как а то все всё но да ты к у же "
        "вы за бы по только ее её мне вот от еще ещё о из это для он она они мы уже очень"
    ).split(),
    "en": (
        "the a an and or but of to in on at for with is are was be it this that "
        "as by from i"
    ).split(),
}


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Получить солёный хэш пароля PBKDF2-SHA256 в виде 'соль$хэш'."""
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Проверить пароль по сохранённому хэшу."""
    try:
        salt_hex, _ = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored_hash)


def _casefold(value: str | None) -> str:
    """SQL-функция: регистронезависимое сравнение, в том числе для кириллицы."""
    return value.casefold() if value else ""


class DatabaseManager:
    """Владеет подключением к SQLite и создаёт структуру базы данных."""

    def __init__(self, db_path: str | Path = config.DB_PATH) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        # Встроенные LIKE и lower() в SQLite не меняют регистр русских букв.
        self.connection.create_function("casefold", 1, _casefold, deterministic=True)

    def initialize(self) -> None:
        """Создать таблицы и при первом запуске заполнить справочники."""
        self.connection.executescript(SCHEMA)
        self._seed_users()
        self._seed_stop_words()
        logger.info("База данных готова: %s", self.db_path)

    def _is_empty(self, table: str) -> bool:
        # Имя таблицы задаётся только внутри класса, не пользователем.
        row = self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        return row[0] == 0

    def _seed_users(self) -> None:
        if not self._is_empty("users"):
            return
        with self.connection:
            self.connection.executemany(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                [(name, hash_password(pwd), role) for name, pwd, role in DEFAULT_USERS],
            )
        logger.info("Созданы пользователи по умолчанию")

    def _seed_stop_words(self) -> None:
        # Только в пустую таблицу: удалённые администратором слова не вернутся.
        if not self._is_empty("stop_words"):
            return
        rows = [
            (word, language)
            for language, words in DEFAULT_STOP_WORDS.items()
            for word in words
        ]
        with self.connection:
            self.connection.executemany(
                "INSERT OR IGNORE INTO stop_words (word, language) VALUES (?, ?)", rows
            )
        logger.info("Загружен базовый список стоп-слов: %d", len(rows))

    def close(self) -> None:
        """Закрыть подключение."""
        self.connection.close()
