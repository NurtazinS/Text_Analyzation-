"""CRUD-операции приложения. Алгоритм 5: динамический поиск по истории."""

from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import dataclass

from database.db_manager import DatabaseManager, verify_password
from services.text_analyzer import AnalysisResult, WordFrequency, extract_mentions

logger = logging.getLogger(__name__)

WORD_PATTERNS = {"ru": re.compile(r"[а-яё]+"), "en": re.compile(r"[a-z]+")}


@dataclass(frozen=True)
class User:
    """Пользователь текущего сеанса."""

    id: int | None
    username: str
    role: str  # 'admin', 'analyst' или 'guest'

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_guest(self) -> bool:
        return self.role == "guest"


GUEST = User(id=None, username="Гость", role="guest")


@dataclass
class StoredAnalysis:
    """Анализ, прочитанный из базы данных."""

    id: int
    username: str
    source_name: str
    raw_text: str
    created_at: str
    result: AnalysisResult


class Repository:
    """Все запросы приложения к базе данных."""

    def __init__(self, db: DatabaseManager) -> None:
        self.conn = db.connection

    # ---------- пользователи ----------
    def authenticate(self, username: str, password: str) -> User | None:
        """Вернуть пользователя при верной паре логин/пароль, иначе None."""
        row = self.conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            logger.warning("Неудачная попытка входа: %r", username)
            return None
        logger.info("Вход выполнен: %s (%s)", row["username"], row["role"])
        return User(row["id"], row["username"], row["role"])

    # ---------- анализы ----------
    def save_analysis(
        self, user: User, source_name: str, raw_text: str, result: AnalysisResult
    ) -> int:
        """Сохранить анализ вместе с частотами и хэштегами одной транзакцией."""
        if user.is_guest:
            raise PermissionError("Анализы гостя не сохраняются в историю.")
        with self.conn:
            cursor = self.conn.execute(
                """INSERT INTO analyses (user_id, source_name, raw_text, word_count,
                       unique_words, char_count, sentence_count, water_percent,
                       readability_score, sentiment_label)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    user.id,
                    source_name,
                    raw_text,
                    result.word_count,
                    result.unique_words,
                    result.char_count,
                    result.sentence_count,
                    result.water_percent,
                    result.readability_score,
                    result.sentiment_label,
                ),
            )
            analysis_id = cursor.lastrowid
            self.conn.executemany(
                """INSERT INTO word_frequencies (analysis_id, word, count, relative_freq)
                   VALUES (?, ?, ?, ?)""",
                [(analysis_id, f.word, f.count, f.relative_freq) for f in result.frequencies],
            )
            self.conn.executemany(
                "INSERT INTO hashtags (analysis_id, tag, count) VALUES (?, ?, ?)",
                [(analysis_id, tag, count) for tag, count in result.hashtags],
            )
        logger.info("Сохранён анализ #%d (%s)", analysis_id, source_name)
        return analysis_id

    @staticmethod
    def _access_filter(user: User) -> tuple[list[str], list[object]]:
        """Условия видимости записей: администратор видит всё, остальные своё."""
        if user.is_admin:
            return [], []
        if user.is_guest:
            return ["0 = 1"], []
        return ["a.user_id = ?"], [user.id]

    def search_analyses(
        self, user: User, query: str = "", source: str | None = None
    ) -> list[sqlite3.Row]:
        """Алгоритм 5: собрать WHERE из роли, подстроки и источника.

        Значения передаются только параметрами, что исключает SQL-инъекции.
        """
        conditions, params = self._access_filter(user)
        needle = query.strip().casefold()
        if needle:
            conditions.append(
                "(instr(casefold(a.raw_text), ?) > 0"
                " OR instr(casefold(a.source_name), ?) > 0)"
            )
            params += [needle, needle]
        if source:
            conditions.append("a.source_name = ?")
            params.append(source)

        sql = (
            "SELECT a.id, a.created_at, u.username, a.source_name, a.word_count,"
            " a.water_percent, a.sentiment_label"
            " FROM analyses AS a JOIN users AS u ON u.id = a.user_id"
        )
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY a.id DESC"
        return self.conn.execute(sql, params).fetchall()

    def list_sources(self, user: User) -> list[str]:
        """Уникальные источники среди доступных пользователю анализов."""
        conditions, params = self._access_filter(user)
        sql = "SELECT DISTINCT a.source_name FROM analyses AS a"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY a.source_name"
        return [row[0] for row in self.conn.execute(sql, params)]

    def get_analysis(self, analysis_id: int, user: User) -> StoredAnalysis | None:
        """Прочитать анализ целиком, если у пользователя есть к нему доступ."""
        conditions, params = self._access_filter(user)
        conditions.append("a.id = ?")
        params.append(analysis_id)
        row = self.conn.execute(
            "SELECT a.*, u.username FROM analyses AS a"
            " JOIN users AS u ON u.id = a.user_id"
            " WHERE " + " AND ".join(conditions),
            params,
        ).fetchone()
        if row is None:
            return None

        frequencies = [
            WordFrequency(r["word"], r["count"], r["relative_freq"])
            for r in self.conn.execute(
                "SELECT word, count, relative_freq FROM word_frequencies"
                " WHERE analysis_id = ? ORDER BY count DESC, word",
                (analysis_id,),
            )
        ]
        tags = [
            (r["tag"], r["count"])
            for r in self.conn.execute(
                "SELECT tag, count FROM hashtags WHERE analysis_id = ?"
                " ORDER BY count DESC, tag",
                (analysis_id,),
            )
        ]
        result = AnalysisResult(
            word_count=row["word_count"],
            unique_words=row["unique_words"],
            char_count=row["char_count"],
            sentence_count=row["sentence_count"],
            water_percent=row["water_percent"],
            readability_score=row["readability_score"],
            sentiment_label=row["sentiment_label"],
            frequencies=frequencies,
            hashtags=tags,
            # Отдельной таблицы упоминаний нет: извлекаем из исходного текста.
            mentions=extract_mentions(row["raw_text"]),
        )
        return StoredAnalysis(
            id=row["id"],
            username=row["username"],
            source_name=row["source_name"],
            raw_text=row["raw_text"],
            created_at=row["created_at"],
            result=result,
        )

    def delete_analysis(self, analysis_id: int, user: User) -> bool:
        """Удалить анализ. Связанные строки удаляются каскадно."""
        if user.is_guest:
            raise PermissionError("Гость не может удалять записи.")
        sql, params = "DELETE FROM analyses WHERE id = ?", [analysis_id]
        if not user.is_admin:
            sql += " AND user_id = ?"
            params.append(user.id)
        with self.conn:
            deleted = self.conn.execute(sql, params).rowcount > 0
        if deleted:
            logger.info("Анализ #%d удалён пользователем %s", analysis_id, user.username)
        else:
            logger.warning("Анализ #%d не удалён (%s)", analysis_id, user.username)
        return deleted

    # ---------- стоп-слова ----------
    def get_stop_words(self) -> set[str]:
        """Актуальное множество стоп-слов для анализатора."""
        return {row["word"] for row in self.conn.execute("SELECT word FROM stop_words")}

    def list_stop_words(self, language: str | None = None, query: str = "") -> list[sqlite3.Row]:
        """Стоп-слова для справочника с фильтрами по языку и подстроке."""
        conditions: list[str] = []
        params: list[object] = []
        needle = query.strip().lower()
        if needle:
            conditions.append("instr(word, ?) > 0")
            params.append(needle)
        if language:
            conditions.append("language = ?")
            params.append(language)
        sql = "SELECT id, word, language FROM stop_words"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY language, word"
        return self.conn.execute(sql, params).fetchall()

    @staticmethod
    def _require_admin(user: User) -> None:
        if not user.is_admin:
            logger.warning("Отказано в доступе к справочнику: %s", user.username)
            raise PermissionError("Изменять справочник может только администратор.")

    def add_stop_word(self, word: str, language: str, user: User) -> int:
        """Добавить стоп-слово (только администратор)."""
        self._require_admin(user)
        word = word.strip().lower()
        if language not in WORD_PATTERNS:
            raise ValueError("Язык должен быть 'ru' или 'en'.")
        if not WORD_PATTERNS[language].fullmatch(word):
            raise ValueError("Введите одно слово из букв выбранного языка.")
        try:
            with self.conn:
                cursor = self.conn.execute(
                    "INSERT INTO stop_words (word, language) VALUES (?, ?)", (word, language)
                )
        except sqlite3.IntegrityError as error:
            raise ValueError(f"Слово «{word}» уже есть в справочнике.") from error
        logger.info("Добавлено стоп-слово: %s (%s)", word, language)
        return cursor.lastrowid

    def delete_stop_word(self, word_id: int, user: User) -> bool:
        """Удалить стоп-слово (только администратор)."""
        self._require_admin(user)
        with self.conn:
            deleted = self.conn.execute(
                "DELETE FROM stop_words WHERE id = ?", (word_id,)
            ).rowcount > 0
        if deleted:
            logger.info("Удалено стоп-слово #%d", word_id)
        return deleted
