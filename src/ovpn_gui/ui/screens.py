"""Базовый экран и стартовые экраны."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class Screen(QWidget):
    """Базовый экран: title показывается в header, home — без кнопки «назад»."""

    title: str = ""
    home: bool = False  # True = home-экран (нет кнопки «назад», левая кнопка = меню)

    def on_shown(self) -> None:
        """Вызывается при каждом показе экрана (после push/pop/show_home)."""
        pass


class HomeScreen(Screen):
    """Заглушка-экран «Home»; расширяется в Task 4."""

    title = "Home"
    home = True

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        label = QLabel("Home")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)
