import asyncio
import os
import time
from concurrent.futures import Future

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from ovpn_gui import dbus_client as dbc
from ovpn_gui.app import AppBundle


class FakeCli:
    def list_configs(self):
        return []


class FakeSessionClient:
    async def get_status(self, path):
        return (2, dbc.MINOR_DISCONNECTED, "")

    async def get_stats(self, path):
        return {}


class FakeConfigClient:
    async def lookup(self, name):
        return []


class FakeReadyThread(QObject):
    """Имитация DbusThread: ready-сигнал с готовым клиентом."""

    ready = Signal(object)

    def __init__(self):
        super().__init__()
        self.client = FakeSessionClient()
        self.config_client = FakeConfigClient()
        self.stopped = False

    def submit(self, coro):
        fut: Future = Future()
        try:
            res = asyncio.new_event_loop().run_until_complete(coro)
            fut.set_result(res)
        except Exception as e:  # noqa: BLE001
            fut.set_exception(e)
        return fut

    def stop(self):
        self.stopped = True

    def wait(self, ms):
        return True


@pytest.fixture(scope="module", autouse=True)
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _pump(qapp, n=30):
    for _ in range(n):
        qapp.processEvents()
        time.sleep(0.01)


def test_bundle_wires_on_dbus_ready(qapp):
    thread = FakeReadyThread()
    bundle = AppBundle(qapp, thread, cli=FakeCli())
    thread.ready.emit(thread.client)
    _pump(qapp)

    assert bundle.manager is not None
    assert bundle.window.windowTitle().lower().startswith("openvpn3")
    # refresh_configs отработал: окно на home-экране
    assert bundle.window.current_screen_name() == "home"
    assert bundle.tray._config_menu.actions() == []


def test_bundle_quit_stops_thread(qapp):
    thread = FakeReadyThread()
    bundle = AppBundle(qapp, thread, cli=FakeCli())
    thread.ready.emit(thread.client)
    _pump(qapp)
    bundle.quit()
    assert thread.stopped


def test_window_close_hides_to_tray(qapp):
    from ovpn_gui.ui.main_window import MainWindow

    win = MainWindow()
    win.show()
    win.close()
    assert win.isHidden()
    win.deleteLater()
