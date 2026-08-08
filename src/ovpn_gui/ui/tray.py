"""Системный трей: иконка-статус (QPainter), контекстное меню, клики."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..models import ConnectionState

_COLORS = {
    ConnectionState.DISCONNECTED: QColor("#8A8A8A"),
    ConnectionState.CONNECTING: QColor("#F5A623"),
    ConnectionState.CONNECTED: QColor("#2EA043"),
    ConnectionState.DISCONNECTING: QColor("#F5A623"),
    ConnectionState.AUTH_REQUIRED: QColor("#F5A623"),
    ConnectionState.ERROR: QColor("#D83A3A"),
}

_LABELS = {
    ConnectionState.DISCONNECTED: "Отключено",
    ConnectionState.CONNECTING: "Подключение...",
    ConnectionState.CONNECTED: "Подключено",
    ConnectionState.DISCONNECTING: "Отключение...",
    ConnectionState.AUTH_REQUIRED: "Требуется авторизация",
    ConnectionState.ERROR: "Ошибка",
}


def _state_icon(state: ConnectionState) -> QIcon:
    """Иконка-статус: цветной круг (DCO/шрифт без ассетов)."""
    size = 32
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    color = _COLORS.get(state, _COLORS[ConnectionState.DISCONNECTED])
    painter.setPen(QPen(color, 2))
    painter.setBrush(color)
    painter.drawEllipse(QRect(6, 6, 20, 20))
    if state is ConnectionState.CONNECTED:
        painter.setPen(QPen(QColor("#FFFFFF"), 2.5))
        font = QFont()
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRect(6, 6, 20, 20), Qt.AlignCenter, "✓")
    painter.end()
    return QIcon(pix)


class TrayIcon(QSystemTrayIcon):
    """Иконка в трее со статусом; ЛКМ — показать/скрыть окно."""

    connectRequested = Signal(str)
    disconnectRequested = Signal(str)
    showWindowRequested = Signal()
    quitRequested = Signal()
    disconnectOnQuitToggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = ConnectionState.DISCONNECTED
        self._active_config: str | None = None
        self._configs: list[str] = []

        self._menu = QMenu()
        self._status_item = self._menu.addAction("OpenVPN3 — Отключено")
        self._status_item.setEnabled(False)
        self._menu.addSeparator()

        self._connect_action = self._menu.addAction("Подключить")
        self._connect_action.triggered.connect(self._on_connect)
        self._disconnect_action = self._menu.addAction("Отключить")
        self._disconnect_action.triggered.connect(self._on_disconnect)
        self._menu.addSeparator()

        self._config_menu = self._menu.addMenu("Конфигурации")
        self._menu.addSeparator()
        self._disconnect_on_quit = self._menu.addAction("Отключать VPN при выходе")
        self._disconnect_on_quit.setCheckable(True)
        self._disconnect_on_quit.toggled.connect(self.disconnectOnQuitToggled)
        self._menu.addSeparator()
        self._menu.addAction("Открыть окно").triggered.connect(
            lambda: self.showWindowRequested.emit()
        )
        self._menu.addAction("Выход").triggered.connect(lambda: self.quitRequested.emit())

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)
        self._rebuild_actions()

    def set_state(self, state: ConnectionState, config: str | None = None) -> None:
        self._state = state
        if config:
            self._active_config = config
        self.setIcon(_state_icon(state))
        name = config or self._active_config or ""
        suffix = f" ({name})" if name else ""
        self.setToolTip(f"OpenVPN3 — {_LABELS.get(state, state.value)}{suffix}")
        self._status_item.setText(f"OpenVPN3 — {_LABELS.get(state, state.value)}{suffix}")
        self._rebuild_actions()

    def set_configs(self, names: list[str]) -> None:
        self._configs = names
        self._rebuild_actions()

    def set_disconnect_on_quit(self, enabled: bool) -> None:
        self._disconnect_on_quit.setChecked(enabled)

    def _rebuild_actions(self) -> None:
        self._connect_action.setEnabled(
            self._active_config is not None
            and self._state in (
                ConnectionState.DISCONNECTED,
                ConnectionState.ERROR,
            )
        )
        self._disconnect_action.setEnabled(
            self._active_config is not None
            and self._state in (
                ConnectionState.CONNECTED,
                ConnectionState.CONNECTING,
                ConnectionState.AUTH_REQUIRED,
                ConnectionState.DISCONNECTING,
                ConnectionState.ERROR,
            )
        )
        self._config_menu.clear()
        for name in self._configs:
            action = self._config_menu.addAction(name)
            action.triggered.connect(lambda _=False, n=name: self.connectRequested.emit(n))

    def _on_connect(self) -> None:
        if self._active_config:
            self.connectRequested.emit(self._active_config)

    def _on_disconnect(self) -> None:
        if self._active_config:
            self.disconnectRequested.emit(self._active_config)

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.showWindowRequested.emit()
