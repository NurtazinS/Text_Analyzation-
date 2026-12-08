"""Экран 3: таблица частот, столбчатая диаграмма, хэштеги и упоминания."""

from __future__ import annotations

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

import config
from ui.screens import BaseScreen, fill_table, heading, make_table, muted_label

TAB_TABLE = "Таблица частот"
TAB_CHART = "Диаграмма"
TAB_SOCIAL = "Хэштеги и упоминания"


class ChartsScreen(BaseScreen):
    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        heading(self, "Визуализация результатов").grid(row=0, column=0, sticky="w")
        self.info = muted_label(self, anchor="w")
        self.info.grid(row=1, column=0, sticky="ew", pady=(4, 6))

        tabs = ctk.CTkTabview(self, fg_color=config.COLOR_CARD)
        tabs.grid(row=2, column=0, sticky="nsew")
        for name in (TAB_TABLE, TAB_CHART, TAB_SOCIAL):
            tabs.add(name)
        self.tabs = tabs
        self._build_table(tabs.tab(TAB_TABLE))
        self._build_chart(tabs.tab(TAB_CHART))
        self._build_social(tabs.tab(TAB_SOCIAL))

    def _build_table(self, tab) -> None:
        frame, self.words_table = make_table(
            tab,
            [
                ("rank", "№", 60, "center"),
                ("word", "Слово", 300, "w"),
                ("count", "Количество", 130, "center"),
                ("share", "Доля, %", 130, "center"),
            ],
        )
        frame.pack(fill="both", expand=True)

    def _build_chart(self, tab) -> None:
        # Figure без pyplot: не копятся окна и процесс корректно завершается.
        self.figure = Figure(figsize=(7, 4), dpi=100, layout="constrained",
                             facecolor=config.COLOR_CARD)
        self.canvas = FigureCanvasTkAgg(self.figure, master=tab)
        widget = self.canvas.get_tk_widget()
        widget.configure(bg=config.COLOR_CARD, highlightthickness=0)
        widget.pack(fill="both", expand=True)

    def _build_social(self, tab) -> None:
        tab.grid_rowconfigure(0, weight=1)
        for column, (attribute, title) in enumerate(
            (("tags_table", "Хэштег"), ("mentions_table", "Упоминание"))
        ):
            tab.grid_columnconfigure(column, weight=1, uniform="social")
            frame, table = make_table(
                tab, [("name", title, 220, "w"), ("count", "Количество", 100, "center")]
            )
            frame.grid(row=0, column=column, sticky="nsew", padx=4)
            setattr(self, attribute, table)

    def on_show(self) -> None:
        current = self.app.current
        if current is None:
            self.info.configure(text="Нет данных: сначала выполните анализ или откройте его из истории.")
            for table in (self.words_table, self.tags_table, self.mentions_table):
                fill_table(table, [])
            self.figure.clear()
            self.canvas.draw_idle()
            return

        result = current.result
        top = result.frequencies[: self.app.top_n]
        self.info.configure(
            text=f"Источник: {current.source_name} · показано слов: {len(top)} "
                 f"из {len(result.frequencies)}"
        )
        fill_table(
            self.words_table,
            [(i, f.word, f.count, f"{f.relative_freq:.2f}") for i, f in enumerate(top, 1)],
        )
        fill_table(self.tags_table, result.hashtags or [("не найдены", "")])
        fill_table(self.mentions_table, result.mentions or [("не найдены", "")])
        self._draw_chart(top[: config.CHART_MAX_BARS])

    def _draw_chart(self, items) -> None:
        self.figure.clear()
        axes = self.figure.add_subplot(111)
        axes.set_facecolor(config.COLOR_CARD)
        if not items:
            axes.axis("off")
            axes.text(0.5, 0.5, "Нет значимых слов", ha="center", va="center",
                      color=config.COLOR_TEXT_MUTED, transform=axes.transAxes)
            self.canvas.draw_idle()
            return

        positions = range(len(items))
        bars = axes.bar(positions, [item.count for item in items],
                        color=config.COLOR_ACCENT, edgecolor=config.COLOR_ACCENT_HOVER)
        axes.set_xticks(list(positions), [item.word for item in items],
                        rotation=45, ha="right")
        axes.bar_label(bars, padding=2, color=config.COLOR_TEXT, fontsize=8)
        axes.set_title(f"Самые частые слова (Top-{len(items)})", color=config.COLOR_TEXT)
        axes.set_ylabel("Количество", color=config.COLOR_TEXT_MUTED)
        axes.yaxis.set_major_locator(MaxNLocator(integer=True))
        axes.margins(y=0.12)
        axes.tick_params(colors=config.COLOR_TEXT_MUTED, labelsize=9)
        for side, spine in axes.spines.items():
            spine.set_visible(side in ("left", "bottom"))
            spine.set_color(config.COLOR_BORDER)
        self.canvas.draw_idle()
