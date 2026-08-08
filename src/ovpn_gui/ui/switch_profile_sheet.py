"""Bottom-sheet «Switch Profile»: модальная панель снизу окна (§3.8)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from ..models import ConfigInfo


class SwitchProfileSheet(QFrame):
    """Панель снизу: заголовок, список профилей (радио), кнопка Select.

    Стиль — objectName "card"; скругление верхних углов покрыто QSS QFrame#card.
    """

    profileSelected = Signal(str)
    closeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Switch Profile")
        title.setObjectName("section-title")
        header.addWidget(title)
        header.addStretch(1)
        close_btn = QPushButton("X")
        close_btn.setObjectName("pill")
        close_btn.setFixedSize(36, 36)
        close_btn.clicked.connect(self.closeRequested)
        header.addWidget(close_btn)
        layout.addLayout(header)

        self._list_layout = QVBoxLayout()
        self._list_layout.setSpacing(8)
        layout.addLayout(self._list_layout)

        layout.addStretch(1)

        self._select_btn = QPushButton("Select")
        self._select_btn.clicked.connect(self._on_select)
        layout.addWidget(self._select_btn)

    def set_profiles(self, configs: list[ConfigInfo], active: str | None) -> None:
        """Перестроить радио-список; конфиг с именем active — выбран."""
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for config in configs:
            radio = QRadioButton(config.name, self)
            radio.setChecked(active == config.name)
            self._list_layout.addWidget(radio)

    def _checked_name(self) -> str | None:
        """Имя выбранного профиля или None, если ничего не выбрано."""
        for i in range(self._list_layout.count()):
            widget = self._list_layout.itemAt(i).widget()
            if isinstance(widget, QRadioButton) and widget.isChecked():
                return widget.text()
        return None

    def _on_select(self) -> None:
        name = self._checked_name()
        if name is not None:
            self.profileSelected.emit(name)
