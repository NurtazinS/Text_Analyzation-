"""Алгоритм 4: формирование и экспорт отчётов в .txt и .csv (UTF-8-SIG)."""

from __future__ import annotations

import csv
import logging
from datetime import datetime
from pathlib import Path

from services.text_analyzer import AnalysisResult

logger = logging.getLogger(__name__)


def _metrics(result: AnalysisResult, source_name: str, created_at: str) -> list[tuple[str, object]]:
    return [
        ("Источник", source_name),
        ("Дата анализа", created_at),
        ("Количество слов", result.word_count),
        ("Уникальных слов", result.unique_words),
        ("Символов (с пробелами)", result.char_count),
        ("Предложений", result.sentence_count),
        ("Водность, %", result.water_percent),
        ("Индекс читаемости", result.readability_score),
        ("Уровень читаемости", result.readability_label),
        ("Время чтения", result.reading_time_text),
        ("Тональность", result.sentiment_label),
    ]


def build_text_report(result: AnalysisResult, source_name: str, created_at: str) -> str:
    """Собрать текстовый отчёт."""
    line = "=" * 60
    parts = [line, "ОТЧЁТ ОБ АНАЛИЗЕ ТЕКСТА", line, ""]
    parts += [f"{name}: {value}" for name, value in _metrics(result, source_name, created_at)]

    parts += ["", "ЧАСТОТНЫЙ АНАЛИЗ", "-" * 60]
    if result.frequencies:
        parts.append(f"{'№':>4}  {'Слово':<30}{'Кол-во':>8}{'Доля, %':>10}")
        parts += [
            f"{rank:>4}  {item.word:<30}{item.count:>8}{item.relative_freq:>10.2f}"
            for rank, item in enumerate(result.frequencies, start=1)
        ]
    else:
        parts.append("Значимые слова не найдены.")

    for title, pairs in (("ХЭШТЕГИ", result.hashtags), ("УПОМИНАНИЯ", result.mentions)):
        parts += ["", title, "-" * 60]
        parts += [f"{name} — {count}" for name, count in pairs] or ["Не найдены."]
    return "\n".join(parts) + "\n"


def _cell(value: object) -> object:
    """Подготовить значение для Excel с русскими региональными настройками."""
    if isinstance(value, float):
        return f"{value:.2f}".replace(".", ",")
    # Строки, начинающиеся с этих знаков, Excel принимает за формулы.
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _write_csv(path: Path, result: AnalysisResult, source_name: str, created_at: str) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")

        def row(*values: object) -> None:
            writer.writerow([_cell(value) for value in values])

        row("Показатель", "Значение")
        for name, value in _metrics(result, source_name, created_at):
            row(name, value)
        row()
        row("Ранг", "Слово", "Количество", "Доля, %")
        for rank, item in enumerate(result.frequencies, start=1):
            row(rank, item.word, item.count, float(item.relative_freq))
        row()
        row("Хэштег", "Количество")
        for tag, count in result.hashtags:
            row(tag, count)
        row()
        row("Упоминание (без @)", "Количество")
        for mention, count in result.mentions:
            row(mention.lstrip("@"), count)


def export_report(
    file_path: str | Path,
    result: AnalysisResult,
    source_name: str,
    created_at: str | None = None,
) -> Path:
    """Сохранить отчёт; формат определяется расширением файла.

    :raises ValueError: расширение отличается от .txt и .csv.
    :raises OSError: файл нельзя записать.
    """
    path = Path(file_path)
    created_at = created_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    extension = path.suffix.lower()
    if extension == ".txt":
        path.write_text(
            build_text_report(result, source_name, created_at), encoding="utf-8-sig"
        )
    elif extension == ".csv":
        _write_csv(path, result, source_name, created_at)
    else:
        raise ValueError("Отчёт можно сохранить только в формате .txt или .csv.")
    logger.info("Отчёт экспортирован: %s", path)
    return path
