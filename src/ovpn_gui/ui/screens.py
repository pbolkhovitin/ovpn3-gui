"""Базовый экран и стартовые экраны."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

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
    """Экран Home (§3.1): URL/Cloud — заглушка (D6), Upload File — импорт .ovpn."""

    title = "Home"
    home = True

    importRequested = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(12)

        intro = QLabel(
            "Connect with <b>Server URL</b> or <b>Cloud ID</b> provided by your Admin"
        )
        intro.setWordWrap(True)
        card_layout.addWidget(intro)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        globe = QLabel("🌐")
        globe.setObjectName("muted")
        url_row.addWidget(globe)
        self._url_edit = QLineEdit()
        self._url_edit.setPlaceholderText("Enter your URL or Cloud ID")
        url_row.addWidget(self._url_edit, 1)
        card_layout.addLayout(url_row)

        self._continue_btn = QPushButton("Continue →")
        self._continue_btn.clicked.connect(self._on_continue)
        card_layout.addWidget(self._continue_btn)

        self._message = QLabel("")
        self._message.setObjectName("muted")
        self._message.setWordWrap(True)
        self._message.hide()
        card_layout.addWidget(self._message)

        layout.addWidget(card)

        upload_card = Card()
        upload_layout = QVBoxLayout(upload_card)
        upload_layout.setContentsMargins(16, 16, 16, 16)
        upload_layout.setSpacing(12)

        upload_title = QLabel("Have a configuration file instead (.ovpn)?")
        upload_title.setWordWrap(True)
        upload_layout.addWidget(upload_title)

        self._upload_btn = QPushButton("☁️ ↑ Upload File")
        self._upload_btn.setObjectName("secondary")
        self._upload_btn.clicked.connect(self._on_upload)
        upload_layout.addWidget(self._upload_btn)

        layout.addWidget(upload_card)
        layout.addStretch(1)

    def _on_continue(self) -> None:
        """Заглушка D6: URL/Cloud показывают тост-сообщение, без скачивания."""
        self._message.setText("Cloud ID не поддерживается — используйте Upload File (.ovpn)")
        self._message.show()

    def _on_upload(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import .ovpn", "", "OpenVPN (*.ovpn *.conf)")
        if not path:
            return
        default = os.path.splitext(os.path.basename(path))[0]
        name, ok = QInputDialog.getText(self, "Profile name", "Name:", text=default)
        if ok and name.strip():
            self.importRequested.emit(path, name.strip())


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
