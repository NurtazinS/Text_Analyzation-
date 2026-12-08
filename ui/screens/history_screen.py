"""Экран 4: история анализов с поиском, фильтром, просмотром, удалением и экспортом."""

from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk

from database.repository import StoredAnalysis
from ui.screens import (
    BaseScreen, Snapshot, card, fill_table, heading, make_table, muted_label,
    secondary_button, set_readonly_text,
)

ALL_SOURCES = "Все источники"
PREVIEW_LIMIT = 1500


class HistoryScreen(BaseScreen):
    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        heading(self, "История анализов").grid(row=0, column=0, sticky="w")

        bar = card(self)
        bar.grid(row=1, column=0, sticky="ew", pady=10)
        self.search = ctk.CTkEntry(bar, width=270, placeholder_text="Поиск по тексту и источнику")
        self.search.pack(side="left", padx=10, pady=10)
        self.search.bind("<Return>", lambda _event: self.refresh())
        self.source_filter = ctk.CTkOptionMenu(
            bar, width=210, values=[ALL_SOURCES], dynamic_resizing=False,
            command=lambda _value: self.refresh(),
        )
        self.source_filter.pack(side="left")
        ctk.CTkButton(bar, text="Найти", width=90, command=self.refresh).pack(side="left", padx=10)
        secondary_button(bar, "Сбросить", self.clear_filters, width=90).pack(side="left")

        self.info = muted_label(self, anchor="w")
        self.info.grid(row=2, column=0, sticky="ew")

        frame, self.table = make_table(
            self,
            [
                ("id", "№", 50, "center"),
                ("date", "Дата", 150, "center"),
                ("user", "Пользователь", 100, "w"),
                ("source", "Источник", 180, "w"),
                ("words", "Слов", 60, "center"),
                ("water", "Вода, %", 70, "center"),
                ("sentiment", "Тональность", 110, "center"),
            ],
        )
        frame.grid(row=3, column=0, sticky="nsew")
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.show_preview())
        self.table.bind("<Double-1>", self._on_double_click)

        self.preview = ctk.CTkTextbox(self, height=130, wrap="word")
        self.preview.grid(row=4, column=0, sticky="ew", pady=8)
        self.preview.configure(state="disabled")

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=5, column=0, sticky="w")
        ctk.CTkButton(buttons, text="Открыть", width=120, command=self.open_selected).pack(side="left")
        secondary_button(buttons, "Экспорт отчёта", self.export_selected, width=140).pack(
            side="left", padx=8
        )
        secondary_button(buttons, "Удалить", self.delete_selected, width=100).pack(side="left")

    def on_show(self) -> None:
        sources = [ALL_SOURCES, *self.app.repository.list_sources(self.app.user)]
        self.source_filter.configure(values=sources)
        if self.source_filter.get() not in sources:
            self.source_filter.set(ALL_SOURCES)
        self.refresh()

    def refresh(self) -> None:
        user = self.app.user
        source = self.source_filter.get()
        rows = self.app.repository.search_analyses(
            user, self.search.get(), None if source == ALL_SOURCES else source
        )
        fill_table(
            self.table,
            [
                (r["id"], r["created_at"], r["username"], r["source_name"], r["word_count"],
                 f"{r['water_percent']:.1f}", r["sentiment_label"])
                for r in rows
            ],
        )
        if user.is_guest:
            message = "Гостевой режим: история доступна только после входа по логину и паролю."
        elif user.is_admin:
            message = f"Найдено записей: {len(rows)} (все пользователи)"
        else:
            message = f"Найдено записей: {len(rows)} (только ваши)"
        self.info.configure(text=message)
        set_readonly_text(self.preview, "")

    def clear_filters(self) -> None:
        if self.search.get():
            self.search.delete(0, "end")
        self.source_filter.set(ALL_SOURCES)
        self.refresh()

    def _selected(self, warn: bool = True) -> StoredAnalysis | None:
        if self.app.user.is_guest:
            if warn:
                messagebox.showwarning("Доступ запрещён", "Гостю история анализов недоступна.")
            return None
        selection = self.table.selection()
        if not selection:
            if warn:
                messagebox.showwarning("История", "Выберите запись в таблице.")
            return None
        analysis_id = int(self.table.set(selection[0], "id"))
        stored = self.app.repository.get_analysis(analysis_id, self.app.user)
        if stored is None and warn:
            messagebox.showerror("История", "Запись не найдена или недоступна.")
        return stored

    def show_preview(self) -> None:
        stored = self._selected(warn=False)
        if stored is None:
            return
        result = stored.result
        text = stored.raw_text[:PREVIEW_LIMIT]
        if len(stored.raw_text) > PREVIEW_LIMIT:
            text += "…"
        top = ", ".join(f"{f.word} ({f.count})" for f in result.frequencies[:8]) or "—"
        set_readonly_text(
            self.preview,
            f"Частые слова: {top}\n"
            f"Читаемость: {result.readability_score:.0f} ({result.readability_label}) · "
            f"время чтения: {result.reading_time_text}\n\n{text}",
        )

    def _on_double_click(self, event) -> None:
        # Двойной щелчок по заголовку не должен открывать запись.
        if self.table.identify_row(event.y):
            self.open_selected()

    def open_selected(self) -> None:
        stored = self._selected()
        if stored is None:
            return
        analyzer = self.app.screens["analyzer"]
        analyzer.show_document(stored.raw_text, stored.source_name, stored.result)
        analyzer.status.configure(text=f"Открыт анализ №{stored.id} от {stored.created_at}")
        self.app.current = Snapshot(
            stored.result, stored.source_name, stored.raw_text, stored.created_at
        )
        self.app.show_screen("analyzer")

    def export_selected(self) -> None:
        stored = self._selected()
        if stored is not None:
            self.app.export_dialog(stored.result, stored.source_name, stored.created_at)

    def delete_selected(self) -> None:
        stored = self._selected()
        if stored is None:
            return
        if not messagebox.askyesno("Удаление", f"Удалить анализ №{stored.id}?"):
            return
        if not self.app.repository.delete_analysis(stored.id, self.app.user):
            messagebox.showerror("Удаление", "Не удалось удалить запись.")
        self.on_show()

    def reset(self) -> None:
        if self.search.get():
            self.search.delete(0, "end")
        self.source_filter.set(ALL_SOURCES)
        fill_table(self.table, [])
        set_readonly_text(self.preview, "")
