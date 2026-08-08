from PySide6.QtCore import QObject, Signal

import pytest

from ovpn_gui import dbus_client as dbc
from ovpn_gui.cli import OpenVPN3Cli
from ovpn_gui.controller import ConnectionManager
from ovpn_gui.dbus_client import AuthRequest
from ovpn_gui.models import ConfigInfo, ConnectionState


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
    def __init__(self):
        self.auth_req = None
        self.connected = []

    async def get_status(self, path):
        return (2, dbc.MINOR_CONNECTED, "")

    async def get_stats(self, path):
        return {"BYTES_OUT": 100}

    async def disconnect(self, path):
        pass

    async def fetch_auth_request(self, path):
        return self.auth_req

    async def connect(self, path):
        self.connected.append(path)

    async def get_device_name(self, path):
        return "tun0"


class FakeConfigClient:
    def __init__(self, paths=None):
        self.paths = paths or []
        self.removed = []
        self.fetched = []

    async def lookup(self, name):
        if isinstance(self.paths, list):
            return self.paths
        return self.paths.get(name, [])

    async def remove(self, path):
        self.removed.append(path)

    async def fetch(self, path):
        self.fetched.append(path)
        return (
            "remote client.signal.lc 11597 udp\n"
            "<auth-user-pass>\nmyuser\nmysecret\n</auth-user-pass>"
        )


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
    dbus = FakeSessionClient()
    m = ConnectionManager(
        cli=OpenVPN3Cli(),
        session_client=dbus,
        config_client=FakeConfigClient(),
        thread=FakeThread(dbus),
        auth=FakeAuth(),
    )
    m._status_timer.stop()
    m._stats_timer.stop()
    m._auth_wait_retries = 1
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


def test_connect_no_auth_issues_connect(manager):
    manager._dbus.auth_req = None
    manager._on_connect_done("cfg", True, "", "/s/1")
    assert manager._dbus.connected == ["/s/1"]
    assert "cfg" in manager._connect_issued


def test_connect_with_auth_waits_then_connects(manager):
    manager._dbus.auth_req = AuthRequest(
        "/s/1", "cfg", [(1, 1, 0, "pk_passphrase", "Passphrase", True)]
    )
    manager._on_connect_done("cfg", True, "", "/s/1")
    assert "cfg" in manager._auth_pending
    assert manager._dbus.connected == []  # Connect ещё не вызывался
    assert manager._auth.fetched == [("/s/1", "cfg")]
    manager._on_auth_submitted("/s/1", True)
    assert manager._dbus.connected == ["/s/1"]
    assert "cfg" not in manager._auth_pending


def test_auth_submit_failure_does_not_connect(manager):
    manager._dbus.auth_req = AuthRequest(
        "/s/1", "cfg", [(1, 1, 0, "pk_passphrase", "Passphrase", True)]
    )
    manager._on_connect_done("cfg", True, "", "/s/1")
    manager._on_auth_submitted("/s/1", False)
    assert manager._dbus.connected == []


def test_reconnect_calls_connect_again(manager):
    """_connect_issued очищается при завершении сессии — повторный Connect() работает."""
    manager._dbus.auth_req = None
    manager._on_connect_done("cfg", True, "", "/s/1")
    manager._on_auth_check("cfg", None)
    assert manager._dbus.connected == ["/s/1"]

    # сессия завершилась
    manager._on_session_gone("cfg")
    assert "cfg" not in manager._connect_issued

    # повторное подключение
    manager._on_connect_done("cfg", True, "", "/s/2")
    manager._on_auth_check("cfg", None)
    assert manager._dbus.connected == ["/s/1", "/s/2"]


def test_disconnected_transition_forgets_state(manager):
    manager._connect_issued.add("cfg")
    manager._auth_pending.add("cfg")
    manager._on_status("cfg", 2, dbc.MINOR_DISCONNECTED)
    assert "cfg" not in manager._connect_issued
    assert "cfg" not in manager._auth_pending


def test_connected_emits_device(manager):
    devices = []
    ips = []
    manager.deviceChanged.connect(lambda n, d: devices.append((n, d)))
    manager.ipChanged.connect(lambda n, i: ips.append((n, i)))
    manager._on_connect_done("cfg", True, "", "/s/1")
    manager._on_status("cfg", 2, dbc.MINOR_CONNECTED)
    assert devices == [("cfg", "tun0")]
    # IP пуст, т.к. tun0 не существует в тестовом окружении
    assert ips == []


def test_import_replaces_duplicates(manager):
    manager._cfg = FakeConfigClient(paths=["/cfg/1", "/cfg/2"])

    class Cli:
        def import_config(self, path, name):
            pass

    manager._cli = Cli()
    manager._import_sync("/tmp/a.ovpn", "cfg")
    assert manager._cfg.removed == ["/cfg/1", "/cfg/2"]


def test_rename_config(manager):
    manager._cfg = FakeConfigClient(paths={
        "old": ["/cfg/old1", "/cfg/old2"],
        "new": [],
    })

    class Cli:
        def __init__(self):
            self.imports = []

        def import_config(self, path, name):
            self.imports.append((path, name))

        def remove_config_by_path(self, path):
            pass

    manager._cli = Cli()
    manager._rename_sync("old", "new")
    assert manager._cfg.fetched == ["/cfg/old1"]
    assert [i[1] for i in manager._cli.imports] == ["new"]
    assert manager._cfg.removed == ["/cfg/old1", "/cfg/old2"]


def test_active_profile_prefers_last_used(manager, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    manager._configs = {
        "vpn-a": ConfigInfo("vpn-a", "2026-08-08 10:00:00"),
        "vpn-b": ConfigInfo("vpn-b"),
    }
    assert manager.active_profile().name == "vpn-a"


def test_active_profile_falls_back_to_first(manager, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    manager._configs = {
        "vpn-a": ConfigInfo("vpn-a"),
        "vpn-b": ConfigInfo("vpn-b"),
    }
    assert manager.active_profile().name == "vpn-a"


def test_set_active_profile_persists(manager, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    manager._configs = {
        "x": ConfigInfo("x"),
        "y": ConfigInfo("y", "2026-01-01 00:00:00"),
    }
    manager.set_active_profile("x")
    assert manager.active_profile().name == "x"
