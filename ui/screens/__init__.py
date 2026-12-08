"""Экраны приложения и общие для них элементы интерфейса."""

from __future__ import annotations

from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Iterable, Sequence

import customtkinter as ctk

import config
from services.text_analyzer import AnalysisResult


@dataclass
class Snapshot:
    """Анализ, открытый сейчас в приложении."""

    result: AnalysisResult
    source_name: str
    text: str
    created_at: str


class BaseScreen(ctk.CTkFrame):
    """Базовый экран: хранит ссылку на приложение."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color=config.COLOR_BG, corner_radius=0)
        self.app = app

    def on_show(self) -> None:
        """Вызывается при каждом открытии экрана."""

    def reset(self) -> None:
        """Очистить данные экрана при выходе пользователя."""


def heading(master, text: str) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=text, font=ctk.CTkFont(size=22, weight="bold"), anchor="w")


def muted_label(master, text: str = "", **kwargs) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=text, text_color=config.COLOR_TEXT_MUTED, **kwargs)


def card(master, **kwargs) -> ctk.CTkFrame:
    return ctk.CTkFrame(master, fg_color=config.COLOR_CARD, corner_radius=10, **kwargs)


def secondary_button(master, text: str, command: Callable[[], None], **kwargs) -> ctk.CTkButton:
    """Кнопка для второстепенных действий (контурная)."""
    return ctk.CTkButton(
        master,
        text=text,
        command=command,
        fg_color="transparent",
        border_width=1,
        border_color=config.COLOR_ACCENT,
        **kwargs,
    )


def style_tables(root) -> None:
    """Тёмный стиль ttk.Treeview с высотой строки по метрикам шрифта."""
    style = ttk.Style(root)
    style.theme_use("clam")
    row_font = tkfont.Font(root=root, family="Segoe UI", size=10)
    # Убираем светлую рамку темы clam: оставляем только область строк.
    style.layout("App.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure(
        "App.Treeview",
        background=config.COLOR_FIELD,
        fieldbackground=config.COLOR_FIELD,
        foreground=config.COLOR_TEXT,
        borderwidth=0,
        font=row_font,
        # Расчёт от шрифта защищает от наложения строк при масштабе 125–150 %.
        rowheight=row_font.metrics("linespace") + 8,
    )
    style.configure(
        "App.Treeview.Heading",
        background=config.COLOR_BORDER,
        foreground=config.COLOR_TEXT,
        relief="flat",
        font=("Segoe UI", 10, "bold"),
    )
    style.map("App.Treeview", background=[("selected", config.COLOR_ACCENT)])
    style.map("App.Treeview.Heading", background=[("active", config.COLOR_ACCENT)])


def make_table(
    master, columns: Sequence[tuple[str, str, int, str]], height: int = 8
) -> tuple[ctk.CTkFrame, ttk.Treeview]:
    """Таблица с прокруткой. Колонка задаётся как (ключ, заголовок, ширина, anchor)."""
    frame = card(master)
    tree = ttk.Treeview(
        frame,
        columns=[column[0] for column in columns],
        show="headings",
        height=height,
        style="App.Treeview",
    )
    for key, title, width, anchor in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=40, anchor=anchor)
    scrollbar = ctk.CTkScrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
    scrollbar.grid(row=0, column=1, sticky="ns", padx=4, pady=8)
    return frame, tree


def fill_table(tree: ttk.Treeview, rows: Iterable[Sequence[object]]) -> None:
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=list(row))


def set_readonly_text(textbox: ctk.CTkTextbox, text: str) -> None:
    textbox.configure(state="normal")
    textbox.delete("1.0", "end")
    textbox.insert("1.0", text)
    textbox.configure(state="disabled")
