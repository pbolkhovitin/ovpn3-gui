"""Базовый экран и стартовые экраны."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import config, settings
from ..models import ConfigInfo, ConnectionState
from .style import DARK, apply_theme
from .widgets import Card, CopyField, PillButton, SectionButton, StatusDot, Toggle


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
    editRequested = Signal()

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

        self._edit_btn = PillButton("✏️")
        self._edit_btn.clicked.connect(self.editRequested)
        layout.addWidget(self._edit_btn)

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
        """Активный профиль по D3: settings.active_profile() -> last_used -> первый."""
        if not configs:
            return None
        explicit = settings.active_profile()
        for cfg in configs:
            if cfg.name == explicit:
                return cfg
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


class EditProfileScreen(Screen):
    """Экран редактирования профиля (§3.9).

    Profile Name редактируется (переименование через saveRequested), остальные
    поля read-only из текста профиля: Server Hostname (remote), Username (inline
    <auth-user-pass>), Server Override — заглушка (D10), Private Key Password —
    поле с 👁 без персиста (D2), Profile ID + копирование.
    """

    title = "Edit Profile"
    home = False

    saveRequested = Signal(str, str)   # (new_name, password)
    deleteRequested = Signal(str)
    passwordChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._name = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 16, 16, 16)
        content_layout.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(8)
        self._profile_title = QLabel("")
        self._profile_title.setObjectName("section-title")
        top.addWidget(self._profile_title)
        top.addStretch(1)
        self._delete_btn = PillButton("🗑")
        self._delete_btn.setToolTip("Удалить профиль")
        self._delete_btn.clicked.connect(self._on_delete)
        top.addWidget(self._delete_btn)
        content_layout.addLayout(top)

        content_layout.addWidget(self._field_label("Profile Name *"))
        self._name_edit = QLineEdit()
        content_layout.addWidget(self._name_edit)

        content_layout.addWidget(self._field_label("Server Hostname"))
        self._host_edit, row = self._lock_row()
        content_layout.addWidget(row)

        content_layout.addWidget(self._field_label("Server Override"))
        self._override_edit = QLineEdit()
        self._override_edit.setReadOnly(True)
        self._override_edit.setEnabled(False)  # заглушка D10
        content_layout.addWidget(self._override_edit)

        content_layout.addWidget(self._field_label("Username *"))
        self._username_edit, row = self._lock_row()
        content_layout.addWidget(row)

        content_layout.addWidget(self._field_label("Private Key Password"))
        password_row = QHBoxLayout()
        password_row.setSpacing(8)
        self._password_edit = QLineEdit()
        self._password_edit.setEchoMode(QLineEdit.Password)
        self._password_edit.textChanged.connect(self.passwordChanged)
        password_row.addWidget(self._password_edit, 1)
        self._eye_btn = QPushButton("👁")
        self._eye_btn.setObjectName("secondary")
        self._eye_btn.setFixedWidth(44)
        self._eye_btn.setToolTip("Показать/скрыть пароль")
        self._eye_btn.clicked.connect(self._toggle_password)
        password_row.addWidget(self._eye_btn)
        content_layout.addLayout(password_row)

        content_layout.addWidget(self._field_label("Profile ID"))
        self._id_field = CopyField()
        content_layout.addWidget(self._id_field)

        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        footer = QWidget()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(16, 8, 16, 16)
        self._save_btn = QPushButton("Save Changes")
        self._save_btn.clicked.connect(self._on_save)
        footer_layout.addWidget(self._save_btn)
        layout.addWidget(footer)

    # ---- вёрстка ----

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("muted")
        return label

    @staticmethod
    def _lock_row() -> tuple[QLineEdit, QWidget]:
        """Read-only поле с замочком 🔒 слева (спека §2.2), текст остаётся сырым."""
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        lock = QLabel("🔒")
        lock.setObjectName("muted")
        layout.addWidget(lock)
        edit = QLineEdit()
        edit.setReadOnly(True)
        layout.addWidget(edit, 1)
        return edit, row

    # ---- данные (заполнение из текста профиля) ----

    def set_profile(self, profile_text: str, config_name: str, config_path: str) -> None:
        """Парсит profile_text и заполняет поля формы.

        remote <host> -> Server Hostname; первая строка после <auth-user-pass>
        -> Username; Profile Name = config_name; Profile ID = config_path.
        Отсутствующие значения заменяются на «—».
        """
        self._name = config_name
        self._profile_title.setText(config_name)
        self._name_edit.setText(config_name)
        self._host_edit.setText(self._parse_remote(profile_text))
        self._override_edit.setText("—")
        self._username_edit.setText(self._parse_username(profile_text))
        self._password_edit.clear()
        self._id_field.set_text(config_path)

    @staticmethod
    def _parse_remote(profile_text: str) -> str:
        for line in profile_text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == "remote":
                return parts[1]
        return "—"

    @staticmethod
    def _parse_username(profile_text: str) -> str:
        lines = profile_text.splitlines()
        for i, line in enumerate(lines):
            if line.strip() == "<auth-user-pass>":
                for nxt in lines[i + 1:]:
                    s = nxt.strip()
                    if s:
                        return s if not s.startswith("</") else "—"
                return "—"
        return "—"

    def current_name(self) -> str:
        return self._name_edit.text().strip()

    def current_host(self) -> str:
        return self._host_edit.text()

    def current_username(self) -> str:
        return self._username_edit.text()

    # ---- действия ----

    def _toggle_password(self) -> None:
        mode = QLineEdit.Normal if self._password_edit.echoMode() == QLineEdit.Password else QLineEdit.Password
        self._password_edit.setEchoMode(mode)

    def _on_save(self) -> None:
        self.saveRequested.emit(self.current_name(), self._password_edit.text())

    def _on_delete(self) -> None:
        result = QMessageBox.question(
            self,
            "Delete Profile",
            f"Delete profile «{self.current_name()}»?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if result == QMessageBox.Yes:
            self.deleteRequested.emit(self._name)


class EmptyScreen(Screen):
    """Экран пустого состояния (§3.4): иконка, заголовок состояния, описание и FAB.

    title задаёт заголовок окна, state_title — заголовок состояния внутри экрана.
    """

    fabClicked = Signal()

    def __init__(self, title: str, description: str, state_title: str | None = None, parent=None):
        super().__init__(parent)
        self.title = title
        self.home = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        layout.addStretch(1)

        icon = QLabel("🛡")
        icon.setStyleSheet("font-size: 56px;")
        icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon)

        self._state_label = QLabel(state_title if state_title is not None else title)
        self._state_label.setObjectName("section-title")
        self._state_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._state_label)

        self._description_label = QLabel(description)
        self._description_label.setObjectName("muted")
        self._description_label.setWordWrap(True)
        self._description_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._description_label)

        layout.addStretch(2)

        self._fab = QPushButton("+")
        self._fab.setObjectName("fab")
        self._fab.setCursor(Qt.PointingHandCursor)
        self._fab.clicked.connect(self.fabClicked)
        layout.addWidget(self._fab, alignment=Qt.AlignRight)


class ProxiesScreen(EmptyScreen):
    """Пустой экран Proxies (§3.4)."""

    def __init__(self, parent=None):
        super().__init__(
            title="Proxies",
            state_title="No proxies found",
            description="No proxies found — proxies let you route VPN traffic through an intermediary.",
            parent=parent,
        )


class CertificatesScreen(EmptyScreen):
    """Пустой экран Certificates & Tokens (§3.4)."""

    def __init__(self, parent=None):
        super().__init__(
            title="Certificates & Tokens",
            state_title="No external certificates found",
            description="No external certificates found — import smart-card / certificate profiles.",
            parent=parent,
        )


class LogScreen(Screen):
    """Экран просмотра логов (§3.7): tail локального лог-файла + follow (D1).

    Читает последние ~500 строк `log_path` (по умолчанию `config.LOG_FILE`),
    перечитывает по `QFileSystemWatcher`, если не нажата Pause.
    Export копирует файл целиком, Clear очищает виджет.
    """

    title = "Logs"
    home = False

    #: сколько последних строк держим в виджете
    _TAIL_LINES = 500

    #: сколько байт от конца файла читать при tail-чтении
    _TAIL_CHUNK = 32 * 1024

    def __init__(self, parent=None, log_path=None):
        super().__init__(parent)
        self._log_path = Path(log_path) if log_path is not None else config.LOG_FILE
        self._paused = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        self._log = QPlainTextEdit()
        self._log.setObjectName("log")
        self._log.setReadOnly(True)
        self._log.setPlaceholderText("[You don't have any logs yet]")
        layout.addWidget(self._log, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._pause_btn = QPushButton("Pause")
        self._pause_btn.setObjectName("secondary")
        self._pause_btn.clicked.connect(self._on_pause)
        row.addWidget(self._pause_btn, 1)

        self._export_btn = QPushButton("↑ Export File")
        self._export_btn.setObjectName("secondary")
        self._export_btn.clicked.connect(self._on_export)
        row.addWidget(self._export_btn, 1)

        self._clear_btn = QPushButton("🗑 Clear")
        self._clear_btn.setObjectName("secondary")
        self._clear_btn.clicked.connect(self.clear_log)
        row.addWidget(self._clear_btn, 1)
        layout.addLayout(row)

        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._on_file_changed)
        if self._log_path.exists():
            self._watcher.addPath(str(self._log_path))

    def on_shown(self) -> None:
        """Обновление при открытии экрана."""
        self._reload()

    def _reload(self) -> None:
        """Перечитать хвост лог-файла, обновить виджет и удержать скролл внизу."""
        self._log.setPlainText(self._read_tail())
        bar = self._log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _read_tail(self) -> str:
        """Последние ~500 строк файла (seek к концу, без чтения всего файла)."""
        if not self._log_path.exists():
            return ""
        try:
            size = self._log_path.stat().st_size
            if size == 0:
                return ""
            pos = max(0, size - self._TAIL_CHUNK)
            with self._log_path.open("r", encoding="utf-8", errors="replace") as fh:
                fh.seek(pos)
                data = fh.read()
        except OSError:
            return ""
        lines = data.splitlines()
        if pos > 0:
            lines = lines[1:]  # отбросить неполную первую строку чанка
        return "\n".join(lines[-self._TAIL_LINES:])

    def _on_file_changed(self, _path=None) -> None:
        """Файл лога изменился — перечитать, если не на паузе."""
        if not self._paused:
            self._reload()

    def _on_pause(self) -> None:
        self._paused = not self._paused
        self._pause_btn.setText("Resume" if self._paused else "Pause")

    def clear_log(self) -> None:
        """Очистить текстовый виджет (кнопка Clear, доступно и для тестов)."""
        self._log.clear()

    def _on_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Log", "openvpn3-gui.log", "Log (*.log *.txt)"
        )
        if not path:
            return
        try:
            shutil.copyfile(self._log_path, path)
        except OSError:
            Path(path).touch()


class SettingsScreen(Screen):
    """Экран настроек (§3.5): Device ID, подразделы, Disconnect Shortcut."""

    title = "Settings"
    home = False

    openScreenRequested = Signal(str)

    #: подразделы; «Appearance» ведёт на экран, остальные — no-op (D5)
    _SECTIONS = ("General", "Launch Preferences", "Appearance", "Advanced Settings")

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        device_card = Card()
        device_layout = QVBoxLayout(device_card)
        device_layout.setContentsMargins(16, 16, 16, 16)
        device_layout.setSpacing(8)

        device_title = QLabel("Device ID")
        device_title.setObjectName("section-title")
        device_layout.addWidget(device_title)

        self._device_field = CopyField(self.device_id())
        device_layout.addWidget(self._device_field)

        layout.addWidget(device_card)

        sections_card = Card()
        sections_layout = QVBoxLayout(sections_card)
        sections_layout.setContentsMargins(0, 8, 0, 8)
        sections_layout.setSpacing(0)

        self._appearance_btn = None
        for text in self._SECTIONS:
            btn = SectionButton(text)
            btn.clicked.connect(lambda _=False, t=text: self._on_section(t))
            sections_layout.addWidget(btn)
            if text == "Appearance":
                self._appearance_btn = btn

        update_btn = SectionButton("Software Update  0.1.0")
        sections_layout.addWidget(update_btn)

        layout.addWidget(sections_card)

        quick_card = Card()
        quick_layout = QVBoxLayout(quick_card)
        quick_layout.setContentsMargins(0, 8, 0, 8)

        self._shortcut_btn = SectionButton("Set Disconnect Shortcut ↗")
        self._shortcut_btn.clicked.connect(lambda: None)
        quick_layout.addWidget(self._shortcut_btn)

        layout.addWidget(quick_card)
        layout.addStretch(1)

    def _device_id(self) -> str:
        """UUID4, один раз создаётся и хранится в QSettings (D7)."""
        settings = QSettings("ovpn3-gui", "ovpn3-gui")
        value = settings.value("device_id", type=str) or ""
        if not value:
            value = uuid.uuid4().hex[:16]
            settings.setValue("device_id", value)
        return value

    def device_id(self) -> str:
        """Публичный доступ к Device ID (для тестов)."""
        return self._device_id()

    def _on_section(self, text: str) -> None:
        if text == "Appearance":
            self.openScreenRequested.emit("appearance")


class _ThemeCard(Card):
    """Карточка выбора темы: иконка + название, клик — выбор (синяя рамка активной)."""

    clicked = Signal()

    def __init__(self, name: str, icon: str, label: str, parent=None):
        super().__init__(parent)
        self.name = name
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 12, 8, 12)
        layout.setSpacing(6)

        icon_label = QLabel(icon)
        icon_label.setAlignment(Qt.AlignCenter)
        icon_label.setStyleSheet("font-size: 24px;")
        layout.addWidget(icon_label)

        name_label = QLabel(label)
        name_label.setAlignment(Qt.AlignCenter)
        name_label.setStyleSheet("font-size: 13px; font-weight: 500; color: #FFFFFF;")
        layout.addWidget(name_label)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class AppearanceScreen(Screen):
    """Экран Appearance (§3.6): выбор темы System/Light/Dark + подтверждение отключения.

    Тема персистится в QSettings ("theme") и применяется к QApplication через apply_theme.
    Активная карточка подсвечена синей рамкой (inline stylesheet из DARK).
    """

    title = "Appearance"
    home = False

    themeChanged = Signal(str)

    #: (имя темы, иконка, подпись)
    _THEMES = (
        ("system", "🖥️", "System"),
        ("light", "☀️", "Light"),
        ("dark", "🌙", "Dark"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cards: dict[str, _ThemeCard] = {}
        self._selected = settings.theme()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        theme_title = QLabel("Theme")
        theme_title.setObjectName("section-title")
        layout.addWidget(theme_title)

        row = QHBoxLayout()
        row.setSpacing(12)
        for name, icon, label in self._THEMES:
            card = _ThemeCard(name, icon, label)
            card.clicked.connect(lambda _=False, n=name: self._select_theme(n))
            row.addWidget(card, 1)
            self._cards[name] = card
        layout.addLayout(row)

        self._toggle = Toggle("Show Confirmation Dialog on Disconnect")
        self._toggle.set_on(settings.confirm_disconnect())
        self._toggle.toggled.connect(settings.set_confirm_disconnect)
        layout.addWidget(self._toggle)

        layout.addStretch(1)
        self._redraw_borders()

    def selected_theme(self) -> str:
        """Выбранная тема (для тестов)."""
        return self._selected

    def _select_theme(self, name: str) -> None:
        if name not in self._cards:
            return
        self._selected = name
        settings.set_theme(name)
        apply_theme(name)
        self._redraw_borders()
        self.themeChanged.emit(name)

    def _redraw_borders(self) -> None:
        for name, card in self._cards.items():
            active = name == self._selected
            card.setStyleSheet(
                "QFrame#card {"
                f"background-color: {DARK['card']};"
                f"border: {2 if active else 1}px solid {DARK['primary'] if active else DARK['border']};"
                "border-radius: 16px;"
                "}"
            )
