"""Экран 2: ввод и загрузка текста, настройки, подсветка и карточки метрик."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import config
from services.file_loader import FileLoadError, load_text
from services.text_analyzer import AnalysisResult, EmptyTextError, TextAnalyzer
from ui.screens import BaseScreen, Snapshot, card, heading, muted_label, secondary_button

logger = logging.getLogger(__name__)

METRICS = (
    ("words", "Слов"),
    ("unique", "Уникальных"),
    ("chars", "Символов"),
    ("sentences", "Предложений"),
    ("water", "Водность"),
    ("readability", "Читаемость (0–100)"),
    ("time", "Время чтения"),
    ("sentiment", "Тональность"),
)
HIGHLIGHT_COLORS = {
    "hashtag": config.COLOR_HASHTAG,
    "mention": config.COLOR_MENTION,
    "stopword": config.COLOR_STOPWORD,
}


class AnalyzerScreen(BaseScreen):
    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self._last_saved: tuple[int, str, str, AnalysisResult] | None = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        heading(self, "Анализ текста").grid(row=0, column=0, sticky="w")
        self._build_toolbar()

        self.textbox = ctk.CTkTextbox(self, wrap="word", border_width=1, undo=True,
                                      font=ctk.CTkFont(size=14))
        self.textbox.grid(row=2, column=0, sticky="nsew")
        for tag, color in HIGHLIGHT_COLORS.items():
            self.textbox.tag_config(tag, foreground=color)

        self._build_actions()
        self._build_metrics()

    def _build_toolbar(self) -> None:
        bar = card(self)
        bar.grid(row=1, column=0, sticky="ew", pady=10)
        ctk.CTkButton(bar, text="Загрузить файл", width=130, command=self.choose_file).pack(
            side="left", padx=10, pady=10
        )
        muted_label(bar, "Источник:").pack(side="left", padx=(6, 4))
        self.source = ctk.CTkComboBox(bar, width=190, values=list(config.SOURCE_PRESETS))
        self.source.pack(side="left")
        muted_label(bar, "Top-N:").pack(side="left", padx=(14, 4))
        self.top_n_menu = ctk.CTkOptionMenu(
            bar, width=70, values=[str(n) for n in config.TOP_N_OPTIONS],
            command=self._change_top_n,
        )
        self.top_n_menu.set(str(config.DEFAULT_TOP_N))
        self.top_n_menu.pack(side="left")
        self.filter_switch = ctk.CTkSwitch(bar, text="Фильтровать стоп-слова")
        self.filter_switch.select()
        self.filter_switch.pack(side="left", padx=14)

    def _build_actions(self) -> None:
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=3, column=0, sticky="ew", pady=8)
        ctk.CTkButton(row, text="Анализировать", width=140, command=self.analyze).pack(side="left")
        secondary_button(row, "Очистить", self.clear, width=100).pack(side="left", padx=8)
        secondary_button(row, "Экспорт отчёта", self.export, width=130).pack(side="left")
        secondary_button(
            row, "К диаграммам", lambda: self.app.show_screen("charts"), width=120
        ).pack(side="left", padx=8)
        for text, color in (
            ("● стоп-слова", config.COLOR_STOPWORD),
            ("● упоминания", config.COLOR_MENTION),
            ("● хэштеги", config.COLOR_HASHTAG),
        ):
            ctk.CTkLabel(row, text=text, text_color=color).pack(side="right", padx=4)

        self.status = muted_label(self, anchor="w")
        self.status.grid(row=4, column=0, sticky="ew")

    def _build_metrics(self) -> None:
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.grid(row=5, column=0, sticky="ew")
        self.metric_labels: dict[str, ctk.CTkLabel] = {}
        for index, (key, title) in enumerate(METRICS):
            row, column = divmod(index, 4)
            grid.grid_columnconfigure(column, weight=1, uniform="metric")
            box = card(grid)
            box.grid(row=row, column=column, sticky="nsew", padx=4, pady=4)
            muted_label(box, title).pack(pady=(6, 0))
            value = ctk.CTkLabel(box, text="—", font=ctk.CTkFont(size=18, weight="bold"))
            value.pack(pady=(0, 6))
            self.metric_labels[key] = value

    # ---------- действия ----------
    def _change_top_n(self, value: str) -> None:
        self.app.top_n = int(value)

    def get_text(self) -> str:
        return self.textbox.get("1.0", "end-1c")

    def choose_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.app,
            title="Выберите файл",
            filetypes=[
                ("Поддерживаемые файлы", "*.txt *.docx *.pdf"),
                ("Все файлы", "*.*"),
            ],
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> None:
        try:
            text = load_text(path)
        except FileLoadError as error:
            logger.warning("Файл отклонён: %s", error)
            messagebox.showerror("Ошибка загрузки", str(error))
            return
        self.show_document(text, Path(path).name, None)
        self.status.configure(text=f"Файл загружен: {Path(path).name}")

    def show_document(self, text: str, source_name: str, result: AnalysisResult | None) -> None:
        """Показать текст и, если есть, готовые метрики (файл или запись истории)."""
        self.textbox.delete("1.0", "end")
        self.textbox.insert("1.0", text)
        self.textbox.edit_reset()
        self.source.set(source_name)
        if result is None:
            self.app.current = None
            self._clear_metrics()
        else:
            self._highlight()
            self._show_metrics(result)

    def analyze(self) -> None:
        text = self.get_text()
        source_name = self.source.get().strip() or config.SOURCE_PRESETS[0]
        try:
            analyzer = TextAnalyzer(self.app.repository.get_stop_words())
            result = analyzer.analyze(text, filter_stop_words=bool(self.filter_switch.get()))
        except EmptyTextError as error:
            logger.warning("Анализ отклонён: %s", error)
            messagebox.showwarning("Анализ", str(error))
            return

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.app.current = Snapshot(result, source_name, text, created_at)
        self._highlight()
        self._show_metrics(result)
        logger.info("Выполнен анализ: %s, слов %d", source_name, result.word_count)
        self.status.configure(text=self._save(source_name, text, result))

    def _save(self, source_name: str, text: str, result: AnalysisResult) -> str:
        """Сохранить в историю и вернуть сообщение для строки состояния."""
        user = self.app.user
        if user.is_guest:
            return "Анализ выполнен. В гостевом режиме он не сохраняется."
        # Повторное нажатие без изменений не должно плодить одинаковые записи.
        if self._last_saved is not None:
            saved_id, *saved = self._last_saved
            if saved == [text, source_name, result] and self.app.repository.get_analysis(
                saved_id, user
            ):
                return f"Без изменений: уже сохранён в истории под №{saved_id}."
        try:
            saved_id = self.app.repository.save_analysis(user, source_name, text, result)
        except sqlite3.Error as error:
            logger.error("Ошибка сохранения анализа: %s", error)
            messagebox.showerror("База данных", f"Не удалось сохранить анализ:\n{error}")
            return "Анализ выполнен, но не сохранён."
        self._last_saved = (saved_id, text, source_name, result)
        return f"Анализ выполнен и сохранён в истории под №{saved_id}."

    def _highlight(self) -> None:
        """Перезаписать текст по частям, назначая теги при вставке.

        Так подсветка не смещается из-за эмодзи, которые Tk считает за два знака.
        """
        text = self.get_text()
        analyzer = TextAnalyzer(self.app.repository.get_stop_words())
        cursor = self.textbox.index("insert")
        self.textbox.delete("1.0", "end")
        position = 0
        for start, end, tag in analyzer.highlight_spans(text[: config.HIGHLIGHT_LIMIT]):
            if start > position:
                self.textbox.insert("end", text[position:start])
            self.textbox.insert("end", text[start:end], tag)
            position = end
        self.textbox.insert("end", text[position:])
        self.textbox.mark_set("insert", cursor)
        self.textbox.edit_reset()

    def _show_metrics(self, result: AnalysisResult) -> None:
        values = {
            "words": str(result.word_count),
            "unique": str(result.unique_words),
            "chars": str(result.char_count),
            "sentences": str(result.sentence_count),
            "water": f"{result.water_percent:.1f} %",
            "readability": f"{result.readability_score:.0f} · {result.readability_label}",
            "time": result.reading_time_text,
            "sentiment": result.sentiment_label,
        }
        for key, value in values.items():
            self.metric_labels[key].configure(text=value)

    def _clear_metrics(self) -> None:
        for label in self.metric_labels.values():
            label.configure(text="—")

    def clear(self) -> None:
        self.textbox.delete("1.0", "end")
        self.textbox.edit_reset()
        self.source.set(config.SOURCE_PRESETS[0])
        self.status.configure(text="")
        self.app.current = None
        self._clear_metrics()

    def export(self) -> None:
        current = self.app.current
        if current is None:
            messagebox.showwarning("Экспорт", "Сначала выполните анализ.")
            return
        self.app.export_dialog(current.result, current.source_name, current.created_at)

    def reset(self) -> None:
        self.clear()
        self._last_saved = None
        self.filter_switch.select()
        self.top_n_menu.set(str(config.DEFAULT_TOP_N))
        self.app.top_n = config.DEFAULT_TOP_N
