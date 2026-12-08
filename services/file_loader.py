"""Алгоритм 1: валидация и извлечение текста из файлов .txt, .docx и .pdf."""

from __future__ import annotations

import codecs
import logging
from pathlib import Path

from docx import Document
from docx.table import Table
from pypdf import PdfReader

import config

logger = logging.getLogger(__name__)


class FileLoadError(Exception):
    """Ошибка загрузки файла с понятным пользователю сообщением."""


def _read_txt(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ("utf-16",)
    else:
        if b"\x00" in data:
            raise FileLoadError("Файл похож на двоичный, а не на текстовый.")
        # utf-8-sig читает и обычный UTF-8; cp1251 нужен для старых файлов Windows.
        encodings = ("utf-8-sig", "cp1251")
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            logger.warning("%s: кодировка %s не подошла", path.name, encoding)
    raise FileLoadError("Не удалось определить кодировку текстового файла.")


def _read_docx(path: Path) -> str:
    parts: list[str] = []
    # Обходим абзацы и таблицы в том порядке, в котором они идут в документе.
    for block in Document(str(path)).iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                cells: list[str] = []
                previous = None
                for cell in row.cells:
                    # Объединённая ячейка возвращается несколько раз подряд.
                    if cell._tc is not previous:
                        cells.append(cell.text)
                    previous = cell._tc
                parts.append(" ".join(cells))
        else:
            parts.append(block.text)
    return "\n".join(parts)


def _read_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    if reader.is_encrypted and not reader.decrypt(""):
        raise FileLoadError("PDF защищён паролем.")
    return "\n".join(page.extract_text() or "" for page in reader.pages)


READERS = {".txt": _read_txt, ".docx": _read_docx, ".pdf": _read_pdf}


def load_text(file_path: str | Path) -> str:
    """Проверить файл и вернуть его текст.

    :raises FileLoadError: файл не найден, пуст, повреждён или не поддерживается.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileLoadError(f"Файл не найден: {path}")

    extension = path.suffix.lower()
    if extension not in config.SUPPORTED_EXTENSIONS:
        supported = ", ".join(config.SUPPORTED_EXTENSIONS)
        raise FileLoadError(
            f"Формат «{extension or 'без расширения'}» не поддерживается. "
            f"Доступны: {supported}."
        )

    size = path.stat().st_size
    if size == 0:
        raise FileLoadError("Файл пуст.")
    if size > config.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise FileLoadError(f"Файл больше {config.MAX_FILE_SIZE_MB} МБ.")

    try:
        text = READERS[extension](path)
    except FileLoadError:
        raise
    except Exception as error:  # библиотеки бросают разные типы на битых файлах
        logger.error("Не удалось прочитать %s: %s", path.name, error)
        raise FileLoadError(
            f"Не удалось прочитать файл «{path.name}». "
            "Возможно, он повреждён или занят другой программой."
        ) from error

    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise FileLoadError("В файле нет текста (возможно, это скан без текстового слоя).")
    logger.info("Загружен файл %s (%d символов)", path.name, len(text))
    return text
