"""Точка входа: QApplication, single-instance, сборка компонентов, wiring."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QSettings
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog, QSystemTrayIcon

from . import config, settings as app_settings
from .auth import AuthController, DbusThread
from .cli import OpenVPN3Cli
from .controller import ConnectionManager
from .notifications import Notifier
from .ui.auth_dialog import AuthDialog
from .ui.main_window import MainWindow
from .ui.style import apply_theme
from .ui.tray import TrayIcon

log = logging.getLogger("ovpn_gui")


def setup_logging(debug: bool, log_file: Path | None = None) -> None:
    """Настройка лога: консоль + файл (~/.cache/ovpn3-gui.log по умолчанию).

    Файл всегда пишется с подробностью отладки; консоль — INFO (или DEBUG
    при --debug). Подробности в логе-файле не зависят от --debug.
    """
    root = logging.getLogger("ovpn_gui")
    root.setLevel(logging.DEBUG)
    root.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    stream = logging.StreamHandler()
    stream.setLevel(logging.DEBUG if debug else logging.INFO)
    stream.setFormatter(fmt)
    root.addHandler(stream)

    path = log_file or config.LOG_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setLevel(logging.DEBUG)  # файл всегда максимально подробный
        fh.setFormatter(fmt)
        root.addHandler(fh)
        log.info("лог пишется в %s", path)
    except OSError as e:
        log.warning("не удалось открыть файл лога %s: %s", path, e)

    def excepthook(exc_type, exc, tb):
        logging.getLogger("ovpn_gui").critical("unhandled exception",
                                               exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = excepthook


class AppBundle:
    """Сборка и связывание компонентов; manager создаётся по готовности D-Bus."""

    def __init__(self, app, dbus_thread: DbusThread, *, autostart: bool = False, cli=None):
        self.app = app
        self.dbus_thread = dbus_thread
        self.autostart = autostart
        self.manager: ConnectionManager | None = None
        self._started = False
        self._prefill_password: str | None = None

        self.window = MainWindow()
        self.tray = TrayIcon()
        self.notifier = Notifier(self.tray)
        self.auth = AuthController(dbus_thread)
        self.cli = cli or OpenVPN3Cli()

        settings = QSettings()
        self.disconnect_on_quit = settings.value("disconnect_on_quit", False, type=bool)
        self.tray.set_disconnect_on_quit(self.disconnect_on_quit)
        self.tray.disconnectOnQuitToggled.connect(
            lambda on: settings.setValue("disconnect_on_quit", on)
        )

        dbus_thread.ready.connect(self._on_dbus_ready)

    def _on_dbus_ready(self, client) -> None:
        manager = ConnectionManager(
            cli=self.cli,
            session_client=client,
            config_client=self.dbus_thread.config_client,
            thread=self.dbus_thread,
            auth=self.auth,
            parent=self.app,
        )
        self.manager = manager
        window = self.window
        ready = window._screens.get("ready")
        home = window._screens.get("home")
        edit = window._screens.get("edit")

        # Ready-экран -> действия
        if ready is not None:
            ready.connectClicked.connect(self._connect_active)
            ready.disconnectClicked.connect(self._disconnect_active)
            ready.switchProfileRequested.connect(self._open_switch_profile)
            ready.editRequested.connect(self._open_edit_profile)
        window.switchProfileSelected.connect(self._on_switch_profile)

        # Home -> импорт
        if home is not None:
            home.importRequested.connect(manager.import_config)

        # Edit Profile
        if edit is not None:
            edit.saveRequested.connect(self._on_edit_save)
            edit.deleteRequested.connect(manager.remove_config)

        # controller -> экраны (напрямую Ready + роутинг window)
        manager.configListChanged.connect(self._on_configs)
        manager.stateChanged.connect(self._on_state)
        manager.statsUpdated.connect(window.on_stats)
        manager.deviceChanged.connect(self._on_device)
        manager.ipChanged.connect(self._on_ip)
        manager.error.connect(self._on_error)

        # трей
        self.tray.connectRequested.connect(manager.connect)
        self.tray.disconnectRequested.connect(self._tray_disconnect)
        self.tray.showWindowRequested.connect(window.show_window)
        self.tray.quitRequested.connect(self.quit)
        manager.notify.connect(self.notifier.notify)

        # auth
        self.auth.authRequired.connect(self._show_auth_dialog)

        self.tray.setVisible(QSystemTrayIcon.isSystemTrayAvailable())
        self._make_ipc_server()
        manager.refresh_configs()
        if not self.autostart:
            window.show()

    def _active(self):
        return self.manager.active_profile() if self.manager else None

    def _on_configs(self, configs) -> None:
        if self.manager is None:
            return
        self.window.on_configs(configs)          # роутинг на текущий экран
        ready = self.window._screens.get("ready")
        if ready is not None:
            ready.on_configs(configs)            # гарантированно
        self.tray.set_configs([c.name for c in configs])
        if not self._started:
            self._started = True
            if self._active() is not None:
                self.window.push("ready")
            else:
                self.window.show_home()
        elif self.window.current_screen_name() == "home" and self._active() is not None:
            self.window.push("ready")   # после импорта первого профиля

    def _on_state(self, name, state) -> None:
        self.window.on_state(name, state)
        ready = self.window._screens.get("ready")
        if ready is not None:
            ready.on_state(name, state)
        self.tray.set_state(state, name)

    def _on_device(self, name, device) -> None:
        self.window.on_device(name, device)
        ready = self.window._screens.get("ready")
        if ready is not None:
            ready.on_device(name, device)

    def _on_ip(self, name, ip) -> None:
        self.window.on_ip(name, ip)
        ready = self.window._screens.get("ready")
        if ready is not None:
            ready.on_ip(name, ip)

    def _on_error(self, msg) -> None:
        log.warning("ui error: %s", msg)
        self.window.on_error(msg)          # роутинг на текущий экран (если есть on_error)
        if self.notifier is not None:
            self.notifier.notify("OpenVPN3", msg, "Warning")

    def _connect_active(self) -> None:
        active = self._active()
        if active is not None:
            self.manager.connect(active.name)

    def _disconnect_active(self) -> None:
        active = self._active()
        if active is None:
            return
        self._disconnect(active.name)

    def _tray_disconnect(self, name) -> None:
        self._disconnect(name)

    def _disconnect(self, name) -> None:
        if self.manager is None:
            return
        if app_settings.confirm_disconnect():
            from PySide6.QtWidgets import QMessageBox
            ret = QMessageBox.question(self.window, "Disconnect", f"Disconnect {name}?")
            if ret != QMessageBox.Yes:
                return
        self.manager.disconnect(name)

    def _open_switch_profile(self) -> None:
        if self.manager is None:
            return
        active = self._active()
        self.window.open_switch_profile(
            list(self.manager._configs.values()),
            active.name if active else None,
        )

    def _on_switch_profile(self, name) -> None:
        if self.manager is not None:
            self.manager.set_active_profile(name)
        # обновить ready-карточку: перевыбрать активный
        ready = self.window._screens.get("ready")
        if ready is not None and self.manager is not None:
            ready.on_configs(list(self.manager._configs.values()))

    def _open_edit_profile(self) -> None:
        if self.manager is None:
            return
        active = self._active()
        if active is None:
            return
        path = self.manager.config_path(active.name)
        if path is None:
            return
        try:
            text = self.manager.profile_text(active.name)
        except Exception as e:  # noqa: BLE001
            self._on_error(f"Не удалось загрузить профиль «{active.name}»: {e}")
            return
        edit = self.window._screens.get("edit")
        if edit is not None:
            edit.set_profile(text, active.name, path)
            self.window.push("edit")

    def _on_edit_save(self, new_name, password) -> None:
        if self.manager is None:
            return
        active = self._active()
        if active is not None and new_name and new_name != active.name:
            self.manager.rename_config(active.name, new_name)
        if password:
            self._prefill_password = password
        self.window.pop()

    def _show_auth_dialog(self, req) -> None:
        dlg = AuthDialog(req, self.window, default_password=self._prefill_password)
        if dlg.exec() == QDialog.Accepted:
            self.auth.submit(req, dlg.values())

    def _make_ipc_server(self) -> None:
        server = QLocalServer()
        if not server.listen(config.SOCKET_NAME):
            QLocalServer.removeServer(config.SOCKET_NAME)
            server.listen(config.SOCKET_NAME)
        server.newConnection.connect(
            lambda: self.window.show_window()
            if server.hasPendingConnections() and server.nextPendingConnection()
            else None
        )
        self._ipc_server = server

    def quit(self) -> None:
        if self.disconnect_on_quit and self.manager is not None:
            for name in list(self.manager.session_paths()):
                self.manager.disconnect(name)
            # ждём завершения отключения (сессии должны исчезнуть)
            deadline = time.monotonic() + 8.0
            while self.manager.session_paths() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.05)
        self.tray.hide()
        self.dbus_thread.stop()
        self.dbus_thread.wait(3000)
        self.app.quit()


def _acquire_single_instance() -> bool:
    """QLockFile; если занят — уведомить первый экземпляр через QLocalSocket."""
    lock = QLockFile(str(config.LOCK_FILE))
    if lock.tryLock(100):
        return True
    sock = QLocalSocket()
    sock.connectToServer(config.SOCKET_NAME)
    if sock.waitForConnected(500):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(200)
    return False


def main() -> int:
    if not _acquire_single_instance():
        return 0

    argv = sys.argv[1:]
    debug = "--debug" in argv
    log_file = None
    if "--log-file" in argv:
        log_file = Path(argv[argv.index("--log-file") + 1])
    setup_logging(debug, log_file)

    app = QApplication(sys.argv)
    app.setApplicationName("ovpn3-gui")
    app.setOrganizationName("ovpn3-gui")
    app.setQuitOnLastWindowClosed(False)
    apply_theme(app_settings.theme())

    dbus_thread = DbusThread()
    bundle = AppBundle(app, dbus_thread, autostart="--autostart" in argv)
    dbus_thread.start()
    app.bundle = bundle  # держим ссылку: bundle владеет window/tray/manager/auth

    return app.exec()
