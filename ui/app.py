"""Главное окно: тема, боковое меню и переключение между пятью экранами."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

import config
from database.repository import Repository, User
from services.report_exporter import export_report
from services.text_analyzer import AnalysisResult
from ui.screens import Snapshot, muted_label, secondary_button, style_tables
from ui.screens.admin_screen import AdminScreen
from ui.screens.analyzer_screen import AnalyzerScreen
from ui.screens.auth_screen import AuthScreen
from ui.screens.charts_screen import ChartsScreen
from ui.screens.history_screen import HistoryScreen

logger = logging.getLogger(__name__)

NAVIGATION = (
    ("analyzer", "Анализатор"),
    ("charts", "Визуализация"),
    ("history", "История"),
    ("admin", "Справочник и лог"),
)
ROLE_NAMES = {"admin": "администратор", "analyst": "аналитик", "guest": "гостевой режим"}
# Коды клавиш Windows для Ctrl+A/C/V/X.
WINDOWS_SHORTCUTS = {65: "<<SelectAll>>", 67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>"}


def apply_theme() -> None:
    """Задать палитру всем виджетам CustomTkinter до их создания."""
    ctk.set_appearance_mode("dark")
    theme = ctk.ThemeManager.theme
    accent, hover = config.COLOR_ACCENT, config.COLOR_ACCENT_HOVER
    text, muted = config.COLOR_TEXT, config.COLOR_TEXT_MUTED
    field, border = config.COLOR_FIELD, config.COLOR_BORDER
    card = config.COLOR_CARD
    overrides = {
        "CTkButton": {"fg_color": accent, "hover_color": hover, "text_color": text,
                      "text_color_disabled": muted},
        "CTkLabel": {"text_color": text},
        "CTkEntry": {"fg_color": field, "border_color": border, "text_color": text,
                     "placeholder_text_color": muted},
        "CTkTextbox": {"fg_color": field, "border_color": border, "text_color": text},
        "CTkSwitch": {"progress_color": accent, "text_color": text},
        "CTkOptionMenu": {"fg_color": border, "button_color": accent,
                          "button_hover_color": hover, "text_color": text},
        "CTkComboBox": {"fg_color": field, "border_color": border, "button_color": accent,
                        "button_hover_color": hover, "text_color": text},
        "DropdownMenu": {"fg_color": card, "hover_color": accent, "text_color": text},
        "CTkSegmentedButton": {"fg_color": border, "selected_color": accent,
                               "selected_hover_color": hover, "unselected_color": border,
                               "unselected_hover_color": card, "text_color": text},
    }
    for widget, values in overrides.items():
        theme[widget].update(values)


class App(ctk.CTk):
    """Главное окно приложения."""

    def __init__(self, repository: Repository) -> None:
        apply_theme()
        super().__init__(fg_color=config.COLOR_BG)
        self.repository = repository
        self.user: User | None = None
        self.current: Snapshot | None = None
        self.top_n = config.DEFAULT_TOP_N

        self.title(config.APP_TITLE)
        self.geometry("1200x760")
        self.minsize(1040, 680)
        style_tables(self)
        if sys.platform == "win32":
            self.bind_all("<Control-KeyPress>", self._layout_independent_shortcut)

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._build_sidebar()

        container = ctk.CTkFrame(self, fg_color=config.COLOR_BG, corner_radius=0)
        container.grid(row=0, column=1, sticky="nsew", padx=16, pady=16)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)
        self.screens = {
            "auth": AuthScreen(container, self),
            "analyzer": AnalyzerScreen(container, self),
            "charts": ChartsScreen(container, self),
            "history": HistoryScreen(container, self),
            "admin": AdminScreen(container, self),
        }
        for screen in self.screens.values():
            screen.grid(row=0, column=0, sticky="nsew")
        self.show_screen("auth")

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=210, fg_color=config.COLOR_CARD, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(len(NAVIGATION) + 1, weight=1)

        ctk.CTkLabel(
            sidebar, text="ТЕКСТОВЫЙ\nАНАЛИЗАТОР", font=ctk.CTkFont(size=18, weight="bold")
        ).grid(row=0, column=0, pady=(24, 20))

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        for row, (name, title) in enumerate(NAVIGATION, start=1):
            button = ctk.CTkButton(
                sidebar, text=title, anchor="w", height=38, fg_color="transparent",
                command=lambda target=name: self.show_screen(target),
            )
            button.grid(row=row, column=0, sticky="ew", padx=12, pady=3)
            self.nav_buttons[name] = button

        self.user_label = muted_label(sidebar, justify="center")
        self.user_label.grid(row=len(NAVIGATION) + 2, column=0, pady=6)
        self.logout_button = secondary_button(sidebar, "Выйти", self.logout)
        self.logout_button.grid(row=len(NAVIGATION) + 3, column=0, sticky="ew", padx=12, pady=(0, 16))

    # ---------- навигация и сеанс ----------
    def show_screen(self, name: str) -> None:
        """Открыть экран; без входа доступен только экран авторизации."""
        if self.user is None:
            name = "auth"
        screen = self.screens[name]
        screen.on_show()
        screen.tkraise()
        for key, button in self.nav_buttons.items():
            button.configure(
                state="disabled" if self.user is None else "normal",
                fg_color=config.COLOR_ACCENT if key == name else "transparent",
            )
        if self.user is None:
            self.user_label.configure(text="Вход не выполнен")
            self.logout_button.configure(state="disabled")
        else:
            self.user_label.configure(
                text=f"{self.user.username}\n{ROLE_NAMES[self.user.role]}"
            )
            self.logout_button.configure(state="normal")

    def login(self, user: User) -> None:
        self.user = user
        self.focus_set()  # убрать фокус со скрытого поля пароля
        self.show_screen("analyzer")

    def logout(self) -> None:
        if self.user is not None:
            logger.info("Выход: %s", self.user.username)
        self.user = None
        self.current = None
        for screen in self.screens.values():
            screen.reset()
        self.show_screen("auth")

    # ---------- общие действия ----------
    def export_dialog(
        self, result: AnalysisResult, source_name: str, created_at: str | None = None
    ) -> None:
        """Спросить имя файла и сохранить отчёт в .txt или .csv."""
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Сохранить отчёт",
            defaultextension=".txt",
            initialfile=f"report_{datetime.now():%Y%m%d_%H%M%S}",
            filetypes=[("Текстовый отчёт", "*.txt"), ("Таблица CSV", "*.csv")],
        )
        if not path:
            return
        try:
            saved = export_report(path, result, source_name, created_at)
        except (OSError, ValueError) as error:
            logger.error("Ошибка экспорта: %s", error)
            messagebox.showerror("Ошибка экспорта", f"Не удалось сохранить отчёт:\n{error}")
            return
        messagebox.showinfo("Экспорт", f"Отчёт сохранён:\n{saved}")

    def _layout_independent_shortcut(self, event) -> str | None:
        """Ctrl+C/V/X/A при русской раскладке (Tk сам их не распознаёт)."""
        action = WINDOWS_SHORTCUTS.get(event.keycode)
        if action and event.keysym.lower() not in ("a", "c", "v", "x"):
            event.widget.event_generate(action)
            return "break"
        return None

    def report_callback_exception(self, exc_type, value, traceback) -> None:
        """Любая необработанная ошибка интерфейса попадает в журнал."""
        logger.error("Необработанная ошибка", exc_info=(exc_type, value, traceback))
        messagebox.showerror(
            "Непредвиденная ошибка", f"{value}\n\nПодробности записаны в журнал."
        )
