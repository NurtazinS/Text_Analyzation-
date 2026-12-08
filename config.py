"""Конфигурация приложения: пути, константы и цветовая палитра."""

from __future__ import annotations

import sys
from pathlib import Path


def _base_dir() -> Path:
    """Вернуть каталог для изменяемых данных (БД и логи).

    В сборке PyInstaller модули распаковываются во временную папку,
    поэтому данные храним рядом с исполняемым файлом.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = _base_dir()
DB_PATH = BASE_DIR / "data" / "analyzer.db"
LOG_PATH = BASE_DIR / "logs" / "app.log"

APP_TITLE = "Текстовый анализатор для социальных сетей"

# Загрузка файлов
SUPPORTED_EXTENSIONS = (".txt", ".docx", ".pdf")
MAX_FILE_SIZE_MB = 10

# Анализ
READING_SPEED_WPM = 180
TOP_N_OPTIONS = (5, 10, 15, 20, 30, 50)
DEFAULT_TOP_N = 15

# Интерфейс
SOURCE_PRESETS = (
    "Ручной ввод",
    "VK",
    "Telegram",
    "Instagram",
    "TikTok",
    "X (Twitter)",
    "Facebook",
)
CHART_MAX_BARS = 30
HIGHLIGHT_LIMIT = 100_000
LOG_VIEW_LINES = 300

# Палитра тёмной темы
COLOR_BG = "#141619"
COLOR_CARD = "#1E2126"
COLOR_FIELD = "#171A1E"
COLOR_BORDER = "#31363F"
COLOR_ACCENT = "#8B1E24"
COLOR_ACCENT_HOVER = "#A8242B"
COLOR_TEXT = "#E0E4EB"
COLOR_TEXT_MUTED = "#8C95A4"

# Цвета подсветки в поле ввода
COLOR_HASHTAG = "#5BB8FF"
COLOR_MENTION = "#6FCF7F"
COLOR_STOPWORD = "#6B7280"
