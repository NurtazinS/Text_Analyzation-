"""Экран 1: вход по логину и паролю или в гостевом режиме."""

from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk

from database.repository import GUEST
from ui.screens import BaseScreen, card, muted_label, secondary_button


class AuthScreen(BaseScreen):
    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        panel = card(self)
        panel.place(relx=0.5, rely=0.45, anchor="center")

        ctk.CTkLabel(panel, text="Вход в систему", font=ctk.CTkFont(size=24, weight="bold")).pack(
            padx=60, pady=(32, 4)
        )
        muted_label(panel, "Анализ текстов для социальных сетей").pack(pady=(0, 20))

        self.username = ctk.CTkEntry(panel, width=280, height=36, placeholder_text="Логин")
        self.username.pack(pady=6)
        self.password = ctk.CTkEntry(
            panel, width=280, height=36, placeholder_text="Пароль", show="•"
        )
        self.password.pack(pady=6)
        self.username.bind("<Return>", lambda _event: self.sign_in())
        self.password.bind("<Return>", lambda _event: self.sign_in())

        ctk.CTkButton(panel, text="Войти", width=280, height=38, command=self.sign_in).pack(
            pady=(16, 6)
        )
        secondary_button(
            panel, "Войти как Гость", self.sign_in_as_guest, width=280, height=38
        ).pack(pady=(0, 8))
        muted_label(panel, "Гостевые анализы не сохраняются в историю").pack(pady=(0, 24))

    def sign_in(self) -> None:
        username = self.username.get().strip()
        password = self.password.get()
        if not username or not password:
            messagebox.showwarning("Вход", "Введите логин и пароль.")
            return
        user = self.app.repository.authenticate(username, password)
        if user is None:
            messagebox.showerror("Ошибка входа", "Неверный логин или пароль.")
            self.password.delete(0, "end")
            return
        self.password.delete(0, "end")
        self.app.login(user)

    def sign_in_as_guest(self) -> None:
        self.app.login(GUEST)

    def reset(self) -> None:
        # Лишний delete() у поля с подсказкой сбивает маску пароля, поэтому проверяем.
        for entry in (self.username, self.password):
            if entry.get():
                entry.delete(0, "end")
        self.focus_set()
