"""Главное окно: header-action-bar, стек экранов, drawer-навигация. X -> трей."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .screens import (
    AppearanceScreen,
    CertificatesScreen,
    EditProfileScreen,
    HomeScreen,
    LogScreen,
    ProxiesScreen,
    ReadyScreen,
    Screen,
    SettingsScreen,
)
from .switch_profile_sheet import SwitchProfileSheet
from .widgets import SectionButton

#: пункты drawer: имя экрана -> подпись
_DRAWER_ITEMS = [
    ("home", "🏠 Home"),
    ("proxies", "⚙️ Proxies"),
    ("certificates", "📜 Certificates & Tokens"),
    ("settings", "⚙️ Settings"),
    ("help", "❓ Help"),
]

#: маппинг пункта drawer на имя экрана (drawer_item_selected)
_DRAWER_ITEM_MAP = {
    "home": "home",
    "proxies": "proxies",
    "certificates": "certificates",
    "settings": "settings",
    "help": "help",
}


class _Backdrop(QWidget):
    """Полупрозрачный затемняющий фон позади drawer; клик закрывает drawer."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background-color: rgba(0, 0, 0, 130);")

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        self.clicked.emit()
        super().mousePressEvent(event)


class HeaderBar(QWidget):
    """Верхняя панель: меню/назад, title по центру, 🏠 и «?» справа."""

    navClicked = Signal()
    homeClicked = Signal()
    helpClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(56)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(8)

        self._nav = QPushButton("≡")
        self._nav.setObjectName("pill")
        self._nav.setFixedSize(36, 36)
        self._nav.clicked.connect(self.navClicked)
        layout.addWidget(self._nav)

        self._title = QLabel("")
        self._title.setObjectName("section-title")
        self._title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._title, 1)

        self._home = QPushButton("🏠")
        self._home.setObjectName("pill")
        self._home.setFixedSize(36, 36)
        self._home.clicked.connect(self.homeClicked)
        layout.addWidget(self._home)

        self._help = QPushButton("?")
        self._help.setObjectName("pill")
        self._help.setFixedSize(36, 36)
        self._help.clicked.connect(self.helpClicked)
        layout.addWidget(self._help)

    def set_title(self, text: str) -> None:
        self._title.setText(text)

    def set_nav_mode(self, mode: str) -> None:
        """'back' — кнопка «←» (поп назад), иначе «≡» (меню/drawer)."""
        self._nav.setText("←" if mode == "back" else "≡")

    def set_home_visible(self, visible: bool) -> None:
        self._home.setVisible(visible)


class Drawer(QFrame):
    """Оверлей-панель слева: Menu + список пунктов + версия."""

    itemSelected = Signal(str)
    closeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setFixedWidth(int(380 * 0.7))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Menu")
        title.setObjectName("section-title")
        header.addWidget(title)
        header.addStretch(1)
        close_btn = QPushButton("X")
        close_btn.setObjectName("pill")
        close_btn.setFixedSize(36, 36)
        close_btn.clicked.connect(self.closeRequested)
        header.addWidget(close_btn)
        layout.addLayout(header)

        for key, text in _DRAWER_ITEMS:
            btn = SectionButton(text)
            btn.clicked.connect(lambda _=False, k=key: self.itemSelected.emit(k))
            layout.addWidget(btn)

        layout.addStretch(1)

        version = QLabel("Current Version: 0.1.0")
        version.setObjectName("muted")
        layout.addWidget(version)


class MainWindow(QMainWindow):
    """Фиксированное окно 380×680 с header, стеком экранов и drawer."""

    # сохранённые сигналы (app.py их подключает; наполнение — в Task 3+)
    connectRequested = Signal(str)
    disconnectRequested = Signal(str)
    restartRequested = Signal(str)
    importRequested = Signal(str, str)
    removeRequested = Signal(str)
    switchProfileSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("OpenVPN3")
        self.setFixedSize(380, 680)

        self._quit_enabled = False
        self._screens: dict[str, Screen] = {}
        self._history: list[str] = []

        central = QWidget()
        vbox = QVBoxLayout(central)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        self._header = HeaderBar()
        self._header.navClicked.connect(self._on_nav_clicked)
        self._header.homeClicked.connect(self.show_home)
        self._header.helpClicked.connect(lambda: self.push("log"))
        vbox.addWidget(self._header)

        self._stack = QStackedWidget()
        vbox.addWidget(self._stack, 1)
        self.setCentralWidget(central)

        self._backdrop = _Backdrop(self)
        self._backdrop.clicked.connect(self.close_drawer)
        self._backdrop.hide()

        self._drawer = Drawer(self)
        self._drawer.itemSelected.connect(self.drawer_item_selected)
        self._drawer.closeRequested.connect(self.close_drawer)
        self._drawer.hide()

        self._backdrop_sheet = _Backdrop(self)
        self._backdrop_sheet.clicked.connect(self.close_switch_profile)
        self._backdrop_sheet.hide()

        self._sheet = SwitchProfileSheet(self)
        self._sheet.profileSelected.connect(self._on_sheet_selected)
        self._sheet.closeRequested.connect(self.close_switch_profile)
        self._sheet.hide()

        self.register_screen("home", HomeScreen())
        self.register_screen("ready", ReadyScreen())
        self.register_screen("proxies", ProxiesScreen())
        self.register_screen("certificates", CertificatesScreen())
        settings_screen = SettingsScreen()
        settings_screen.openScreenRequested.connect(self.push)
        self.register_screen("settings", settings_screen)
        self.register_screen("appearance", AppearanceScreen())
        self.register_screen("log", LogScreen())
        self.register_screen("edit", EditProfileScreen())
        self.show_home()
        self._position_overlays()

    # ---- навигация ----

    def register_screen(self, name: str, screen: Screen) -> None:
        self._screens[name] = screen
        self._stack.addWidget(screen)

    def push(self, name: str) -> None:
        if name not in self._screens:
            return
        self._history.append(name)
        self._show(name)

    def pop(self) -> None:
        if not self._history:
            return
        self._history.pop()
        if self._history:
            self._show(self._history[-1])
        elif "home" in self._screens:
            self._show("home")

    def show_home(self) -> None:
        self._history.clear()
        if "home" in self._screens:
            self._history.append("home")
            self._show("home")

    def current_screen_name(self) -> str | None:
        current = self._stack.currentWidget()
        for name, screen in self._screens.items():
            if screen is current:
                return name
        return None

    def _show(self, name: str) -> None:
        self._stack.setCurrentWidget(self._screens[name])
        self._update_header()
        self._screens[name].on_shown()

    def _current_screen(self) -> Screen | None:
        name = self.current_screen_name()
        return self._screens.get(name) if name else None

    def _update_header(self) -> None:
        screen = self._current_screen()
        if screen is None:
            self._header.set_title("")
            self._header.set_nav_mode("menu")
            self._header.set_home_visible(False)
            return
        self._header.set_title(screen.title)
        if screen.home:
            self._header.set_nav_mode("menu")
            self._header.set_home_visible(False)
        else:
            self._header.set_nav_mode("back")
            self._header.set_home_visible(True)

    def _on_nav_clicked(self) -> None:
        screen = self._current_screen()
        if screen is not None and not screen.home:
            self.pop()
        else:
            self.open_drawer()

    # ---- drawer ----

    def open_drawer(self) -> None:
        self._position_overlays()
        self._backdrop.show()
        self._backdrop.raise_()
        self._drawer.show()
        self._drawer.raise_()

    def close_drawer(self) -> None:
        self._drawer.hide()
        self._backdrop.hide()

    def drawer_item_selected(self, item: str) -> None:
        self.close_drawer()
        target = _DRAWER_ITEM_MAP.get(item, item)
        if target == "home":
            self.show_home()
        else:
            self.push(target)

    def _position_overlays(self) -> None:
        self._backdrop.setGeometry(0, 0, self.width(), self.height())
        self._drawer.setGeometry(0, 0, max(1, int(self.width() * 0.7)), self.height())
        self._backdrop_sheet.setGeometry(0, 0, self.width(), self.height())
        sheet_h = max(300, self._sheet.sizeHint().height())
        self._sheet.setGeometry(0, max(0, self.height() - sheet_h), self.width(), sheet_h)

    # ---- switch profile sheet ----

    def open_switch_profile(self, configs: list, active: str | None) -> None:
        self._sheet.set_profiles(configs, active)
        self._position_overlays()
        self._backdrop_sheet.show()
        self._backdrop_sheet.raise_()
        self._sheet.show()
        self._sheet.raise_()

    def close_switch_profile(self) -> None:
        self._sheet.hide()
        self._backdrop_sheet.hide()

    def _on_sheet_selected(self, name: str) -> None:
        self.close_switch_profile()
        self.switchProfileSelected.emit(name)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        self._position_overlays()

    # ---- маршрутизация данных на текущий экран (AppBundle их подключает) ----

    def _route(self, method: str, *args) -> None:
        screen = self._current_screen()
        if screen is not None and hasattr(screen, method):
            getattr(screen, method)(*args)

    def on_configs(self, configs) -> None:
        self._route("on_configs", configs)

    def on_state(self, name, state) -> None:
        self._route("on_state", name, state)

    def on_stats(self, name, stats) -> None:
        self._route("on_stats", name, stats)

    def on_device(self, name, device) -> None:
        self._route("on_device", name, device)

    def on_ip(self, name, ip) -> None:
        self._route("on_ip", name, ip)

    def on_error(self, msg) -> None:
        self._route("on_error", msg)

    # ---- сворачивание в трей ----

    def set_quit_enabled(self, enabled: bool) -> None:
        self._quit_enabled = enabled

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._quit_enabled:
            event.accept()
            return
        event.ignore()
        self.hide()

    def show_window(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
