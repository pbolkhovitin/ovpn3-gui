import asyncio

import pytest

from ovpn_gui.dbus_client import (
    AuthRequest,
    OpenVPN3SessionClient,
    MINOR_AUTH,
    MINOR_CONNECTED,
    MINOR_CONNECTING,
    MGR_PATH,
)


class FakeIface:
    """Имитация интерфейса net.openvpn.v3.sessions (dbus-next ProxyInterface)."""

    def __init__(self):
        self.calls = []

    async def call_new_tunnel(self, cfg):
        self.calls.append(("new_tunnel", cfg))
        return "/net/openvpn/v3/sessions/1"

    async def call_fetch_available_sessions(self):
        self.calls.append(("fetch_available_sessions",))
        return ["/net/openvpn/v3/sessions/1"]

    async def get_status(self):
        return (2, MINOR_CONNECTED, "")

    async def get_statistics(self):
        return {"BYTES_OUT": 10, "PACKETS_IN": 5}

    async def get_config_name(self):
        return "test-auth"

    async def get_device_name(self):
        return "tun0"

    async def get_owner(self):
        return 1000

    async def get_backend_pid(self):
        return 4242

    async def call_user_input_queue_get_type_group(self):
        return [(1, 1)]

    async def call_user_input_queue_fetch(self, group, typ, idx):
        if idx == 0:
            return (1, 1, 0, "username", "Auth User name", False)
        if idx == 1:
            return (1, 1, 1, "password", "Auth Password", True)
        raise Exception("no more elements")

    async def call_user_input_provide(self, *a):
        self.calls.append(("provide", a))

    async def call_connect(self):
        self.calls.append(("connect",))

    async def call_disconnect(self):
        self.calls.append(("disconnect",))

    async def call_restart(self):
        self.calls.append(("restart",))

    async def call_pause(self):
        self.calls.append(("pause",))

    async def call_resume(self):
        self.calls.append(("resume",))

    async def call_remove(self):
        self.calls.append(("remove",))

    async def call_fetch(self):
        self.calls.append(("fetch",))
        return "remote client.signal.lc 11597 udp\n<auth-user-pass>\nmyuser\nmysecret\n</auth-user-pass>"


class FakeIntro:
    def __init__(self, names):
        self.interfaces = [type("I", (), {"name": n})() for n in names]


class FakeProxy:
    def __init__(self, path):
        self._iface = FakeIface()
        self.path = path

    def get_interface(self, _name):
        return self._iface


class FakeBus:
    """Имитация dbus_next.aio.MessageBus с корректной интроспекцией."""

    def __init__(self):
        self.proxies = {}

    async def introspect(self, name, _path):
        return FakeIntro([name])

    def get_proxy_object(self, name, path, _introspection):
        if path not in self.proxies:
            self.proxies[path] = FakeProxy(path)
        return self.proxies[path]

    def iface(self, path="/net/openvpn/v3/sessions/1"):
        return self.proxies[path]._iface


@pytest.fixture
def client():
    return OpenVPN3SessionClient(FakeBus())

def test_status_codes():
    assert MINOR_AUTH == 4
    assert MINOR_CONNECTING == 6
    assert MINOR_CONNECTED == 7


def test_new_tunnel(client):
    path = asyncio.run(client.new_tunnel("/config/x"))
    assert path == "/net/openvpn/v3/sessions/1"
    assert client._bus.iface(MGR_PATH).calls[0] == ("new_tunnel", "/config/x")


def test_fetch_available(client):
    assert asyncio.run(client.fetch_available()) == ["/net/openvpn/v3/sessions/1"]
    assert client._bus.iface(MGR_PATH).calls == [("fetch_available_sessions",)]


def test_status_and_stats(client):
    assert asyncio.run(client.get_status("/s/1")) == (2, 7, "")
    assert asyncio.run(client.get_stats("/s/1")) == {"BYTES_OUT": 10, "PACKETS_IN": 5}


def test_fetch_auth_request_builds_elements(client):
    req = asyncio.run(client.fetch_auth_request("/s/1"))
    assert isinstance(req, AuthRequest)
    assert req.session_path == "/s/1"
    assert req.session_name == "test-auth"
    assert [e[3] for e in req.elements] == ["username", "password"]
    assert req.elements[1][5] is True  # password hidden
    assert req.fields["password"] == (1, 1, 1)


def test_provide_input(client):
    asyncio.run(client.provide_input("/s/1", 1, 1, 1, "secret"))
    assert client._bus.iface("/s/1").calls[0] == ("provide", (1, 1, 1, "secret"))


def test_session_control(client):
    for coro, name in (
        (client.connect("/s/1"), "connect"),
        (client.disconnect("/s/1"), "disconnect"),
        (client.restart("/s/1"), "restart"),
        (client.pause("/s/1"), "pause"),
        (client.resume("/s/1"), "resume"),
    ):
        asyncio.run(coro)
    assert [c[0] for c in client._bus.iface("/s/1").calls] == [
        "connect", "disconnect", "restart", "pause", "resume",
    ]


def test_config_remove_uses_dbus():
    from ovpn_gui.dbus_client import ConfigDBusClient

    bus = FakeBus()
    cfg = ConfigDBusClient(bus)
    asyncio.run(cfg.remove("/net/openvpn/v3/configuration/1"))
    assert bus.iface("/net/openvpn/v3/configuration/1").calls == [("remove",)]


def test_config_fetch():
    from ovpn_gui.dbus_client import ConfigDBusClient

    bus = FakeBus()
    cfg = ConfigDBusClient(bus)
    text = asyncio.run(cfg.fetch("/net/openvpn/v3/configuration/1"))
    assert text == (
        "remote client.signal.lc 11597 udp\n"
        "<auth-user-pass>\nmyuser\nmysecret\n</auth-user-pass>"
    )
    assert bus.iface("/net/openvpn/v3/configuration/1").calls == [("fetch",)]
