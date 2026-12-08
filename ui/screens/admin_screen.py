"""Экран 5: справочник стоп-слов и просмотр системного журнала."""

from __future__ import annotations

import logging
from collections import deque
from tkinter import messagebox

import customtkinter as ctk

import config
from ui.screens import (
    BaseScreen, card, fill_table, heading, make_table, muted_label,
    secondary_button, set_readonly_text,
)

logger = logging.getLogger(__name__)

ALL_LANGUAGES = "все"


class AdminScreen(BaseScreen):
    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=2, uniform="admin")
        self.grid_columnconfigure(1, weight=3, uniform="admin")
        self.grid_rowconfigure(1, weight=1)
        heading(self, "Справочник стоп-слов и системный журнал").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10)
        )
        self._build_dictionary()
        self._build_log()

    def _build_dictionary(self) -> None:
        panel = card(self)
        panel.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)

        filters = ctk.CTkFrame(panel, fg_color="transparent")
        filters.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        self.search = ctk.CTkEntry(filters, placeholder_text="Поиск слова")
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<KeyRelease>", lambda _event: self.refresh_words())
        self.language_filter = ctk.CTkOptionMenu(
            filters, width=70, values=[ALL_LANGUAGES, "ru", "en"],
            command=lambda _value: self.refresh_words(),
        )
        self.language_filter.pack(side="left", padx=(6, 0))

        frame, self.table = make_table(
            panel, [("word", "Стоп-слово", 150, "w"), ("language", "Язык", 60, "center")]
        )
        frame.grid(row=1, column=0, sticky="nsew", padx=4)

        add = ctk.CTkFrame(panel, fg_color="transparent")
        add.grid(row=2, column=0, sticky="ew", padx=10, pady=6)
        self.new_word = ctk.CTkEntry(add, placeholder_text="Новое слово")
        self.new_word.pack(side="left", fill="x", expand=True)
        self.new_word.bind("<Return>", lambda _event: self.add_word())
        self.new_language = ctk.CTkOptionMenu(add, width=70, values=["ru", "en"])
        self.new_language.pack(side="left", padx=6)
        ctk.CTkButton(add, text="Добавить", width=90, command=self.add_word).pack(side="left")

        bottom = ctk.CTkFrame(panel, fg_color="transparent")
        bottom.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 10))
        secondary_button(bottom, "Удалить выбранные", self.delete_words, width=150).pack(side="left")
        self.count_label = muted_label(bottom)
        self.count_label.pack(side="right")

    def _build_log(self) -> None:
        panel = card(self)
        panel.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        muted_label(top, f"Последние {config.LOG_VIEW_LINES} строк logs/app.log").pack(side="left")
        secondary_button(top, "Обновить", self.refresh_log, width=100).pack(side="right")
        self.log_box = ctk.CTkTextbox(panel, wrap="none",
                                      font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.log_box.configure(state="disabled")

    def on_show(self) -> None:
        self.refresh_words()
        self.refresh_log()

    def refresh_words(self) -> None:
        language = self.language_filter.get()
        rows = self.app.repository.list_stop_words(
            None if language == ALL_LANGUAGES else language, self.search.get()
        )
        self.table.delete(*self.table.get_children())
        for row in rows:
            self.table.insert("", "end", iid=str(row["id"]), values=(row["word"], row["language"]))
        self.count_label.configure(text=f"Слов: {len(rows)}")

    def refresh_log(self) -> None:
        if self.app.user is None or not self.app.user.is_admin:
            set_readonly_text(self.log_box, "Системный журнал доступен только администратору.")
            return
        try:
            with config.LOG_PATH.open(encoding="utf-8", errors="replace") as stream:
                content = "".join(deque(stream, maxlen=config.LOG_VIEW_LINES))
        except FileNotFoundError:
            content = "Журнал пока пуст."
        except OSError as error:
            content = f"Не удалось прочитать журнал: {error}"
        set_readonly_text(self.log_box, content)
        self.log_box.see("end")

    def _ensure_admin(self) -> bool:
        if self.app.user.is_admin:
            return True
        logger.warning("Отказано в доступе к справочнику: %s", self.app.user.username)
        messagebox.showerror(
            "Доступ запрещён", "Изменять справочник может только администратор."
        )
        return False

    def add_word(self) -> None:
        if not self._ensure_admin():
            return
        try:
            self.app.repository.add_stop_word(
                self.new_word.get(), self.new_language.get(), self.app.user
            )
        except ValueError as error:
            messagebox.showwarning("Справочник", str(error))
            return
        self.new_word.delete(0, "end")
        self.refresh_words()
        self.refresh_log()

    def delete_words(self) -> None:
        if not self._ensure_admin():
            return
        selection = self.table.selection()
        if not selection:
            messagebox.showwarning("Справочник", "Выберите слова для удаления.")
            return
        if not messagebox.askyesno("Удаление", f"Удалить выбранные слова: {len(selection)}?"):
            return
        for item in selection:
            self.app.repository.delete_stop_word(int(item), self.app.user)
        self.refresh_words()
        self.refresh_log()

    def reset(self) -> None:
        for entry in (self.search, self.new_word):
            if entry.get():
                entry.delete(0, "end")
        self.language_filter.set(ALL_LANGUAGES)
        set_readonly_text(self.log_box, "")
