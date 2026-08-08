"""Нотификации через системный трей (Windows-style toasts)."""

from __future__ import annotations

from PySide6.QtWidgets import QSystemTrayIcon


class Notifier:
    def __init__(self, tray: QSystemTrayIcon):
        self._tray = tray

    def notify(self, title: str, body: str, role: str = "Message") -> None:
        icon = {
            "Message": QSystemTrayIcon.Information,
            "Warning": QSystemTrayIcon.Warning,
            "Critical": QSystemTrayIcon.Critical,
        }.get(role, QSystemTrayIcon.Information)
        self._tray.showMessage(title, body, icon, 5000)
