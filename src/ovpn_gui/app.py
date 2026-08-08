"""Точка входа: QApplication, single-instance, сборка компонентов, wiring."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QSettings
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog, QSystemTrayIcon

from . import config
from .auth import AuthController, DbusThread
from .cli import OpenVPN3Cli
from .controller import ConnectionManager
from .notifications import Notifier
from .ui.auth_dialog import AuthDialog
from .ui.main_window import MainWindow
from .ui.style import DARK, build_qss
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

        # трей <-> controller
        self.tray.connectRequested.connect(manager.connect)
        self.tray.disconnectRequested.connect(manager.disconnect)
        self.tray.showWindowRequested.connect(self.window.show_window)
        self.tray.quitRequested.connect(self.quit)
        manager.stateChanged.connect(
            lambda name, state: self.tray.set_state(state, name)
        )
        manager.configListChanged.connect(
            lambda cfgs: self.tray.set_configs([c.name for c in cfgs])
        )
        manager.notify.connect(self.notifier.notify)

        # окно <-> controller
        self.window.connectRequested.connect(manager.connect)
        self.window.disconnectRequested.connect(manager.disconnect)
        self.window.restartRequested.connect(manager.restart)
        self.window.importRequested.connect(manager.import_config)
        self.window.removeRequested.connect(manager.remove_config)
        manager.stateChanged.connect(self.window.on_state)
        manager.configListChanged.connect(self.window.on_configs)
        manager.statsUpdated.connect(self.window.on_stats)
        manager.deviceChanged.connect(self.window.on_device)
        manager.ipChanged.connect(self.window.on_ip)
        manager.error.connect(self.window.on_error)

        # auth-диалог
        self.auth.authRequired.connect(self._show_auth_dialog)

        self.tray.setVisible(QSystemTrayIcon.isSystemTrayAvailable())
        self._make_ipc_server()
        manager.refresh_configs()
        if not self.autostart:
            self.window.show()

    def _show_auth_dialog(self, req) -> None:
        dlg = AuthDialog(req, self.window)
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
    app.setStyleSheet(build_qss(DARK))

    dbus_thread = DbusThread()
    bundle = AppBundle(app, dbus_thread, autostart="--autostart" in argv)
    dbus_thread.start()

    return app.exec()
