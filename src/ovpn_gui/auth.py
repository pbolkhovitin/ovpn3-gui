from __future__ import annotations

import asyncio
import logging
import threading

from PySide6.QtCore import QObject, QThread, Signal

from dbus_next import BusType
from dbus_next.aio import MessageBus

from .dbus_client import AuthRequest, ConfigDBusClient, OpenVPN3SessionClient

log = logging.getLogger("ovpn_gui.auth")


class DbusThread(QThread):
    """QThread с asyncio-лупом, владеет MessageBus и D-Bus клиентами.

    Готовность сигналится сигналом `ready` с клиентом сессий; любые корутины
    исполняются потокобезопасно через `submit()` (asyncio.run_coroutine_threadsafe).
    """

    ready = Signal(object)  # OpenVPN3SessionClient

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ready_evt = threading.Event()
        self.client: OpenVPN3SessionClient | None = None
        self.config_client: ConfigDBusClient | None = None

    def run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._setup())
        self._loop.run_forever()

    async def _setup(self) -> None:
        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        self.client = OpenVPN3SessionClient(bus)
        self.config_client = ConfigDBusClient(bus)
        self._ready_evt.set()
        self.ready.emit(self.client)

    def submit(self, coro):
        """Выполнить корутину в D-Bus потоке; вернуть concurrent.futures.Future."""
        if not self._ready_evt.wait(timeout=15):
            raise RuntimeError("D-Bus thread did not become ready in time")
        if self._loop is None or self.client is None:
            raise RuntimeError("D-Bus thread not running")
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def stop(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)


class AuthController(QObject):
    """Мост «сессия требует кредов» -> диалог; ввод -> UserInputProvide.

    fetch() находит AuthRequest по сессии (статус MINOR_AUTH) и эмитит
    authRequired; submit() передаёт значения элементов через D-Bus.
    """

    authRequired = Signal(object)        # AuthRequest
    authSubmitted = Signal(str, bool)    # session_path, ok

    def __init__(self, thread: DbusThread, parent: QObject | None = None):
        super().__init__(parent)
        self._thread = thread

    def fetch(self, session_path: str, session_name: str = "") -> None:
        client = self._thread.client
        if client is None:
            return
        fut = self._thread.submit(client.fetch_auth_request(session_path))
        fut.add_done_callback(lambda f: self._on_fetched(f, session_name))

    def _on_fetched(self, future, session_name: str) -> None:
        try:
            req: AuthRequest | None = future.result()
        except Exception as e:  # noqa: BLE001
            log.warning("не удалось получить auth-запрос: %s", e)
            req = None
        if req is not None:
            if session_name:
                req.session_name = session_name
            log.info("auth-запрос для %s: %s", req.session_name,
                     [e[3] for e in req.elements])
            self.authRequired.emit(req)

    def submit(self, req: AuthRequest, values: dict[str, str]) -> None:
        client = self._thread.client
        if client is None:
            return

        async def go() -> None:
            for name, value in values.items():
                key = req.fields.get(name)
                if key is None:
                    continue
                group, typ, idx = key
                await client.provide_input(req.session_path, group, typ, idx, value)

        fut = self._thread.submit(go())
        fut.add_done_callback(lambda f: self._on_submitted(f, req.session_path))

    def _on_submitted(self, future, session_path: str) -> None:
        ok = False
        try:
            future.result()
            ok = True
        except Exception as e:  # noqa: BLE001
            log.warning("не удалось отправить креды (%s): %s", session_path, e)
        log.info("креды отправлены для %s: ok=%s", session_path, ok)
        self.authSubmitted.emit(session_path, ok)
