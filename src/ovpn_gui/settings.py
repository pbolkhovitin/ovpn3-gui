"""Тонкая обёртка над QSettings("ovpn3-gui", "ovpn3-gui") для пользовательских настроек.

Темы: "system" | "light" | "dark" (D4). Подтверждение при отключении — по умолчанию OFF (D9).
"""

from __future__ import annotations

from PySide6.QtCore import QSettings

_ORG = "ovpn3-gui"
_APP = "ovpn3-gui"

THEMES = ("system", "light", "dark")


def _settings() -> QSettings:
    return QSettings(_ORG, _APP)


def theme() -> str:
    """Текущая тема: "system"|"light"|"dark", по умолчанию "system"."""
    value = _settings().value("theme", "system", type=str)
    return value if value in THEMES else "system"


def set_theme(name: str) -> None:
    if name not in THEMES:
        raise ValueError(f"unknown theme: {name!r}")
    _settings().setValue("theme", name)


def active_profile() -> str:
    """Явно выбранный профиль (D3), пустая строка, если не выбран."""
    return str(_settings().value("active_profile", "", type=str))


def confirm_disconnect() -> bool:
    """Показывать ли диалог подтверждения при отключении (D9, по умолчанию False)."""
    return bool(_settings().value("confirm_disconnect", False, type=bool))


def set_confirm_disconnect(on: bool) -> None:
    _settings().setValue("confirm_disconnect", bool(on))
