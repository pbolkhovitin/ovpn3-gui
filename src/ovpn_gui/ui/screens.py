"""Базовый экран и стартовые экраны."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..models import ConfigInfo, ConnectionState
from .widgets import Card, PillButton, StatusDot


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


class ReadyScreen(Screen):
    """Экран «Ready to connect»: активный профиль, Connect/Disconnect, Switch Profile.

    Данные приходят из MainWindow._route (on_configs/on_state/on_device/on_ip).
    Активный профиль по D3: конфиг с last_used, иначе первый в списке.
    """

    title = "Ready to connect"
    home = True

    connectClicked = Signal()
    disconnectClicked = Signal()
    switchProfileRequested = Signal()

    #: состояния, при которых primary-кнопка действует как «Disconnect»
    _DISCONNECT_STATES = (
        ConnectionState.CONNECTED,
        ConnectionState.CONNECTING,
        ConnectionState.AUTH_REQUIRED,
        ConnectionState.DISCONNECTING,
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._profile: ConfigInfo | None = None
        self._state = ConnectionState.DISCONNECTED
        self._device = ""
        self._ip = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        self._heading = QLabel("Ready to connect")
        self._heading.setObjectName("section-title")
        self._heading.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._heading)

        self._card = Card()
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(4)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._dot = StatusDot(size=12)
        row.addWidget(self._dot)
        self._title_label = QLabel("")
        self._title_label.setStyleSheet("font-weight: bold; color: #FFFFFF;")
        row.addWidget(self._title_label, 1)
        card_layout.addLayout(row)

        self._subtitle = QLabel("")
        self._subtitle.setObjectName("muted")
        card_layout.addWidget(self._subtitle)

        layout.addWidget(self._card)

        self._connect_btn = QPushButton("Connect")
        self._connect_btn.clicked.connect(self._on_connect_clicked)
        layout.addWidget(self._connect_btn)

        self._device_label = QLabel("")
        self._device_label.setObjectName("muted")
        self._device_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._device_label)

        layout.addStretch(1)

        self._switch_btn = PillButton("Switch Profile")
        self._switch_btn.clicked.connect(self.switchProfileRequested)
        layout.addWidget(self._switch_btn)

        self._set_state(ConnectionState.DISCONNECTED)

    # ---- данные (вызываются из MainWindow._route) ----

    def on_configs(self, configs: list) -> None:
        active = self._select_active(configs)
        self._profile = active
        self._device = ""
        self._ip = ""
        if active is not None:
            self._title_label.setText(active.name)
            self._subtitle.setText(active.name)
            self._card.setVisible(True)
        else:
            self._title_label.setText("")
            self._subtitle.setText("")
            self._card.setVisible(False)
        self._set_state(self._state)

    def on_state(self, name, state) -> None:
        if self._profile is not None and name == self._profile.name:
            self._set_state(state)

    def on_device(self, name, device) -> None:
        if self._profile is not None and name == self._profile.name:
            self._device = device
            self._refresh_status_line()

    def on_ip(self, name, ip) -> None:
        if self._profile is not None and name == self._profile.name:
            self._ip = ip
            self._refresh_status_line()

    def on_stats(self, name, stats) -> None:
        pass

    def on_error(self, msg) -> None:
        pass

    # ---- внутреннее ----

    @staticmethod
    def _select_active(configs: list) -> ConfigInfo | None:
        """Активный профиль по D3: конфиг с last_used, иначе первый."""
        if not configs:
            return None
        return max(configs, key=lambda c: (c.last_used is not None, c.last_used or ""))

    def _set_state(self, state: ConnectionState) -> None:
        self._state = state
        self._dot.set_state(state)
        is_disconnect = state in self._DISCONNECT_STATES
        self._connect_btn.setText("Disconnect" if is_disconnect else "Connect")
        self._connect_btn.setEnabled(self._profile is not None)
        self._refresh_status_line()

    def _refresh_status_line(self) -> None:
        device_ip = " · ".join(p for p in (self._device, self._ip) if p)
        if self._state is ConnectionState.CONNECTED:
            line = "Подключено" if not device_ip else f"Подключено · {device_ip}"
        else:
            line = device_ip
        self._device_label.setText(line)

    def _on_connect_clicked(self) -> None:
        if self._state in self._DISCONNECT_STATES:
            self.disconnectClicked.emit()
        else:
            self.connectClicked.emit()
