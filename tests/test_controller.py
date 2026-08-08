from PySide6.QtCore import QObject, Signal

import pytest

from ovpn_gui import dbus_client as dbc
from ovpn_gui.cli import OpenVPN3Cli
from ovpn_gui.controller import ConnectionManager
from ovpn_gui.models import ConnectionState


class FakeThread:
    """submit() возвращает Future с результатом корутины (синхронно)."""

    def __init__(self, client=None):
        self.client = client

    def submit(self, coro):
        import asyncio
        from concurrent.futures import Future

        fut = Future()
        try:
            res = asyncio.new_event_loop().run_until_complete(coro)
            fut.set_result(res)
        except Exception as e:  # noqa: BLE001
            fut.set_exception(e)
        return fut


class FakeSessionClient:
    async def get_status(self, path):
        return (2, dbc.MINOR_CONNECTED, "")

    async def get_stats(self, path):
        return {"BYTES_OUT": 100}

    async def disconnect(self, path):
        pass


class FakeConfigClient:
    def __init__(self, paths=None):
        self.paths = paths or []

    async def lookup(self, name):
        return self.paths


class FakeAuth(QObject):
    """Фейк AuthController: только сигнал authSubmitted и fetch()."""

    authSubmitted = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fetched = []

    def fetch(self, session_path, session_name=""):
        self.fetched.append((session_path, session_name))


@pytest.fixture
def manager():
    m = ConnectionManager(
        cli=OpenVPN3Cli(),
        session_client=FakeSessionClient(),
        config_client=FakeConfigClient(),
        thread=FakeThread(),
        auth=FakeAuth(),
    )
    m._status_timer.stop()
    m._stats_timer.stop()
    yield m
    m.deleteLater()


def test_minor_mapping(manager):
    manager._on_status("cfg", 2, dbc.MINOR_CONNECTED)
    assert manager.state("cfg") is ConnectionState.CONNECTED
    manager._on_status("cfg", 2, dbc.MINOR_AUTH)
    assert manager.state("cfg") is ConnectionState.AUTH_REQUIRED
    manager._on_status("cfg", 2, dbc.MINOR_CONNECTING)
    assert manager.state("cfg") is ConnectionState.CONNECTING
    manager._on_status("cfg", 2, dbc.MINOR_FAILED)
    assert manager.state("cfg") is ConnectionState.ERROR
    manager._on_status("cfg", 2, dbc.MINOR_DISCONNECTED)
    assert manager.state("cfg") is ConnectionState.DISCONNECTED


def test_state_changed_emitted_once(manager):
    seen = []
    manager.stateChanged.connect(lambda n, s: seen.append((n, s)))
    manager._on_status("cfg", 2, dbc.MINOR_CONNECTED)
    manager._on_status("cfg", 2, dbc.MINOR_CONNECTED)  # повтор не эмитится
    assert seen == [("cfg", ConnectionState.CONNECTED)]


def test_auth_triggers_fetch(manager):
    manager._sessions["cfg"] = "/s/1"
    manager._on_status("cfg", 2, dbc.MINOR_AUTH)
    assert manager._auth.fetched == [("/s/1", "cfg")]


def test_connect_stores_session_and_state(manager):
    manager._on_connect_done("cfg", True, "", "/net/openvpn/v3/sessions/1")
    assert manager.session_path("cfg") == "/net/openvpn/v3/sessions/1"
    assert manager.state("cfg") is ConnectionState.CONNECTING


def test_connect_failure_emits_error(manager):
    errs = []
    manager.error.connect(lambda msg: errs.append(msg))
    manager._on_connect_done("cfg", False, "config not found", "")
    assert errs and "cfg" in errs[0]


def test_disconnect_pending_cleared_on_disconnected(manager):
    manager._sessions["cfg"] = "/s/1"
    manager._on_connect_done("cfg", True, "", "/s/1")
    manager.disconnect("cfg")
    assert "cfg" in manager._pending_disconnect
    manager._on_status("cfg", 2, dbc.MINOR_DISCONNECTED)
    assert "cfg" not in manager._pending_disconnect


def test_configs_removed_clears_session(manager):
    manager._sessions["old"] = "/s/old"
    manager._states["old"] = ConnectionState.CONNECTED
    manager._on_configs([])
    assert "old" not in manager._sessions
    assert manager.state("old") is ConnectionState.DISCONNECTED


def test_session_gone_emits_disconnected(manager):
    manager._sessions["cfg"] = "/s/1"
    manager._states["cfg"] = ConnectionState.CONNECTED
    seen = []
    notified = []
    manager.stateChanged.connect(lambda n, s: seen.append((n, s)))
    manager.notify.connect(lambda *a: notified.append(a))
    manager._on_session_gone("cfg")
    assert "cfg" not in manager._sessions
    assert seen == [("cfg", ConnectionState.DISCONNECTED)]
    assert notified


def test_import_replaces_duplicates(manager):
    manager._cfg = FakeConfigClient(paths=["/cfg/1", "/cfg/2"])
    removed = []

    class Cli:
        def remove_config_by_path(self, p):
            removed.append(p)

        def import_config(self, path, name):
            pass

    manager._cli = Cli()
    manager._import_sync("/tmp/a.ovpn", "cfg")
    assert removed == ["/cfg/1", "/cfg/2"]
