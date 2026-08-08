"""Дизайн-система: тёмная тема в стиле OpenVPN Connect v3.9.0 (и светлая).

Палитры вынесены в словари-токены, из которых `build_qss` собирает QSS-строку
с `{token}`-подстановкой. API: `build_qss(theme)` + `resolve_theme(name)` —
используется для переключения тем (Task 6).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

Theme = dict[str, str]

SANS = "Inter, Roboto, Cantarell, Noto Sans, sans-serif"
MONO = "JetBrains Mono, Consolas, monospace"

DARK: Theme = {
    "bg": "#10121D",
    "card": "#1D202F",
    "element": "#2D3247",
    "primary": "#1E5AD0",
    "text": "#FFFFFF",
    "text2": "#C4C9D8",
    "muted": "#6C7289",
    "error": "#D01E3C",
    "border": "#2D3247",
}

LIGHT: Theme = {
    "bg": "#FAFAFA",
    "card": "#FFFFFF",
    "element": "#F0F0F0",
    "primary": "#0F6CBD",
    "text": "#1B1B1B",
    "text2": "#616161",
    "muted": "#9A9A9A",
    "error": "#D01E3C",
    "border": "#E1E1E1",
}

_PALETTES = {"dark": DARK, "light": LIGHT}


def resolve_theme(name: str) -> Theme:
    """Вернуть палитру по имени; "system" выбирает DARK/LIGHT по системной схеме."""
    if name in ("dark", "light"):
        return _PALETTES[name]
    hints = QApplication.styleHints()
    if hints.colorScheme() == Qt.ColorScheme.Dark:
        return DARK
    return LIGHT


def apply_theme(name: str) -> None:
    """Применить тему по имени к текущему QApplication (resolve_theme + build_qss)."""
    app = QApplication.instance()
    if app is not None:
        app.setStyleSheet(build_qss(resolve_theme(name)))


def _mix(hex_color: str, factor: float) -> str:
    """Затемнить (factor < 1) или осветлить (factor > 1) hex-цвет."""
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    r = min(255, max(0, int(r * factor)))
    g = min(255, max(0, int(g * factor)))
    b = min(255, max(0, int(b * factor)))
    return f"#{r:02X}{g:02X}{b:02X}"


def build_qss(theme: Theme) -> str:
    t = theme
    primary_hover = _mix(t["primary"], 1.12)
    primary_pressed = _mix(t["primary"], 0.86)
    return f"""
QWidget {{
    background-color: {t["bg"]};
    color: {t["text"]};
    font-family: {SANS};
    font-size: 13px;
}}
QMainWindow {{
    background-color: {t["bg"]};
}}
QFrame#card {{
    background-color: {t["card"]};
    border: 1px solid {t["border"]};
    border-radius: 16px;
}}
QPushButton {{
    background-color: {t["primary"]};
    color: {t["text"]};
    border: none;
    border-radius: 8px;
    padding: 0 20px;
    min-height: 44px;
    font-size: 14px;
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: {primary_hover};
}}
QPushButton:pressed {{
    background-color: {primary_pressed};
}}
QPushButton:disabled {{
    background-color: {t["element"]};
    color: {t["muted"]};
}}
QPushButton#secondary {{
    background-color: {t["element"]};
    color: {t["text"]};
}}
QPushButton#secondary:hover {{
    background-color: {_mix(t["element"], 1.15)};
}}
QPushButton#secondary:pressed {{
    background-color: {_mix(t["element"], 0.9)};
}}
QPushButton#pill {{
    background-color: transparent;
    color: {t["text2"]};
    border: 1px solid {t["border"]};
    border-radius: 50%;
    min-height: 32px;
}}
QPushButton#pill:hover {{
    background-color: {t["element"]};
    color: {t["text"]};
}}
QLineEdit {{
    background-color: {t["bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 8px 12px;
    selection-background-color: {t["primary"]};
}}
QLineEdit:focus {{
    border-color: {t["primary"]};
}}
QComboBox {{
    background-color: {t["bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 8px 12px;
}}
QComboBox:focus {{
    border-color: {t["primary"]};
}}
QComboBox::drop-down {{
    border: none;
    width: 28px;
}}
QListWidget {{
    background-color: {t["bg"]};
    color: {t["text2"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    outline: none;
    padding: 4px;
}}
QListWidget::item {{
    padding: 10px 12px;
    border-radius: 8px;
    margin: 2px;
}}
QListWidget::item:hover {{
    background-color: {t["element"]};
    color: {t["text"]};
}}
QListWidget::item:selected {{
    background-color: {t["primary"]};
    color: {t["text"]};
}}
QPlainTextEdit#log {{
    background-color: {t["bg"]};
    color: {t["text2"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    font-family: {MONO};
    font-size: 12px;
}}
QMenu {{
    background-color: {t["card"]};
    color: {t["text2"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 8px 28px 8px 12px;
    border-radius: 8px;
}}
QMenu::item:selected {{
    background-color: {t["element"]};
    color: {t["text"]};
}}
QMenu::item:disabled {{
    color: {t["muted"]};
}}
QCheckBox {{
    color: {t["text2"]};
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 38px;
    height: 20px;
    border: 1px solid {t["border"]};
    border-radius: 10px;
    background-color: {t["bg"]};
}}
QCheckBox::indicator:checked {{
    background-color: {t["primary"]};
    border-color: {t["primary"]};
}}
QRadioButton {{
    color: {t["text2"]};
    spacing: 8px;
}}
QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {t["border"]};
    border-radius: 9px;
    background-color: {t["bg"]};
}}
QRadioButton::indicator:checked {{
    background-color: {t["primary"]};
    border-color: {t["primary"]};
}}
QLabel#section-title {{
    font-size: 16px;
    font-weight: 600;
    color: {t["text"]};
}}
QLabel#muted {{
    color: {t["muted"]};
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QPushButton#fab {{
    background-color: {t["primary"]};
    color: {t["text"]};
    border: none;
    border-radius: 14px;
    min-height: 48px;
    min-width: 48px;
    font-size: 22px;
}}
QPushButton#fab:hover {{
    background-color: {primary_hover};
}}
QPushButton#fab:pressed {{
    background-color: {primary_pressed};
}}
"""
