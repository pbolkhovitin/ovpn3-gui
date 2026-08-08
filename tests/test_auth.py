import asyncio
from concurrent.futures import Future

import pytest

from ovpn_gui.auth import AuthController
from ovpn_gui.dbus_client import AuthRequest


class FakeThread:
    """Имитация DbusThread: submit() исполняет корутину синхронно."""

    def __init__(self, client):
        self.client = client
        self.submitted = []

    def submit(self, coro):
        self.submitted.append(coro)
        fut: Future = Future()
        try:
            res = asyncio.new_event_loop().run_until_complete(coro)
            fut.set_result(res)
        except Exception as e:  # noqa: BLE001
            fut.set_exception(e)
        return fut


class FakeClient:
    async def fetch_auth_request(self, session_path):
        return AuthRequest(
            session_path=session_path,
            session_name="cfg",
            elements=[
                (1, 1, 0, "username", "Auth User name", False),
                (1, 1, 1, "password", "Auth Password", True),
            ],
        )

    async def provide_input(self, session_path, group, typ, idx, value):
        self.provided.append((session_path, group, typ, idx, value))


@pytest.fixture
def controller():
    ctrl = AuthController(FakeThread(FakeClient()))
    return ctrl


def test_emits_auth_required(controller):
    got = []
    controller.authRequired.connect(lambda r: got.append(r))
    controller.fetch("/net/openvpn/v3/sessions/1")
    assert got
    req = got[0]
    assert req.session_path == "/net/openvpn/v3/sessions/1"
    assert [e[3] for e in req.elements] == ["username", "password"]


def test_submit_provides_values():
    client = FakeClient()
    client.provided = []
    ctrl = AuthController(FakeThread(client))
    submitted = []
    ctrl.authSubmitted.connect(lambda p, ok: submitted.append((p, ok)))
    req = AuthRequest(
        session_path="/s/1",
        session_name="cfg",
        elements=[
            (1, 1, 0, "username", "Auth User name", False),
            (1, 1, 1, "password", "Auth Password", True),
        ],
    )
    ctrl.submit(req, {"username": "u", "password": "p"})
    assert client.provided == [
        ("/s/1", 1, 1, 0, "u"),
        ("/s/1", 1, 1, 1, "p"),
    ]
    assert submitted == [("/s/1", True)]


def test_submit_ignores_unknown_fields():
    client = FakeClient()
    client.provided = []
    ctrl = AuthController(FakeThread(client))
    req = AuthRequest(
        session_path="/s/1",
        session_name="cfg",
        elements=[(1, 1, 0, "username", "Auth User name", False)],
    )
    ctrl.submit(req, {"otp": "123456"})
    assert client.provided == []
