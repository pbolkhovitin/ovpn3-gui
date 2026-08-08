"""Переиспользуемые виджеты дизайн-системы (Card, SectionButton, Toggle, ...)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from ..models import ConnectionState

_STATE_COLORS = {
    ConnectionState.DISCONNECTED: "#D01E3C",
    ConnectionState.ERROR: "#D01E3C",
    ConnectionState.CONNECTING: "#1E5AD0",
    ConnectionState.AUTH_REQUIRED: "#1E5AD0",
    ConnectionState.DISCONNECTING: "#1E5AD0",
    ConnectionState.CONNECTED: "#2EA043",
}


class Card(QFrame):
    """Карточка с закруглённым фоном (стиль из QSS QFrame#card)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")


class SectionButton(QPushButton):
    """Строка списка: текст слева, стрелка «›» справа (objectName="section")."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("section")
        self.setCursor(Qt.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(8)

        self._label = QLabel(text)
        layout.addWidget(self._label, 1)

        self._arrow = QLabel("›")
        self._arrow.setObjectName("muted")
        layout.addWidget(self._arrow)

    def text(self) -> str:
        return self._label.text()

    def set_text(self, text: str) -> None:
        self._label.setText(text)


class PillButton(QPushButton):
    """Овальная кнопка с обводкой (стиль из QSS QPushButton#pill)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("pill")


class Toggle(QCheckBox):
    """Переключатель-свитч (стиль индикатора из QSS QCheckBox::indicator)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("toggle")

    @property
    def is_on(self) -> bool:
        return self.isChecked()

    def set_on(self, on: bool) -> None:
        self.setChecked(on)


class StatusDot(QWidget):
    """Цветной кружок-индикатор статуса."""

    def __init__(self, parent=None, size: int = 12):
        super().__init__(parent)
        self._size = size
        self._color = QColor("#D01E3C")
        self.setFixedSize(size, size)

    def set_color(self, hex_color: str) -> None:
        self._color = QColor(hex_color)
        self.update()

    def set_state(self, state: ConnectionState) -> None:
        self.set_color(_STATE_COLORS.get(state, "#D01E3C"))

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(self.rect())
        painter.end()


class CopyField(QWidget):
    """Read-only поле с кнопкой копирования «📋»."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._edit = QLineEdit(text)
        self._edit.setReadOnly(True)

        self._btn = QPushButton("📋")
        self._btn.setObjectName("secondary")
        self._btn.setFixedWidth(44)
        self._btn.setToolTip("Копировать")
        self._btn.clicked.connect(self._copy)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._edit, 1)
        layout.addWidget(self._btn)

    def text(self) -> str:
        return self._edit.text()

    def set_text(self, text: str) -> None:
        self._edit.setText(text)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self._edit.text())
