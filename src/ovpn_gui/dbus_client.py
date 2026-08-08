from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

log = logging.getLogger("ovpn_gui.dbus")

BUS_NAME = "net.openvpn.v3.sessions"
MGR_PATH = "/net/openvpn/v3/sessions"

CFG_BUS_NAME = "net.openvpn.v3.configuration"
CFG_MGR_PATH = "/net/openvpn/v3/configuration"

# minor-коды статуса при major=2 (Connection) — openvpn3-linux src/dbus/constants.hpp.
# Проверено эмпирически: (2,4)=нужны креды, (2,6)=CONNECTING, (2,7)=CONNECTED.
MINOR_AUTH = 4            # CFG_REQUIRE_USER
MINOR_INIT = 5            # CONN_INIT
MINOR_CONNECTING = 6
MINOR_CONNECTED = 7
MINOR_DISCONNECTING = 8
MINOR_DISCONNECTED = 9
MINOR_FAILED = 10
MINOR_AUTH_FAILED = 11
MINOR_RECONNECTING = 12
MINOR_PAUSED = 14
MINOR_RESUMING = 15


@dataclass
class AuthRequest:
    """Запрос кредов сессии: элементы UserInputQueue (group, type, idx, name, prompt, hidden)."""

    session_path: str
    session_name: str
    elements: list[tuple[int, int, int, str, str, bool]]

    @property
    def fields(self) -> dict[str, tuple[int, int, int]]:
        """Имя элемента -> (group, type, idx) для UserInputProvide."""
        return {el[3]: (el[0], el[1], el[2]) for el in self.elements}


class OpenVPN3SessionClient:
    """Клиент D-Bus net.openvpn.v3.sessions (dbus_next.aio).

    Полный флоу проверен эмпирически (см. docs/superpowers/plans/2026-08-08-ovpn3-gui.md):
    NewTunnel -> UserInputQueueFetch/Provide -> Connect -> опрос status -> Disconnect.
    """

    def __init__(self, bus):
        self._bus = bus
        self._intro_cache: dict[str, object] = {}

    async def _get_proxy(self, name: str, path: str, tries: int = 3):
        intro = self._intro_cache.get(path)
        for attempt in range(tries):
            if intro is None or not any(i.name == name for i in intro.interfaces):
                try:
                    intro = await self._bus.introspect(name, path)
                except Exception:
                    intro = None
                if intro is not None and any(i.name == name for i in intro.interfaces):
                    self._intro_cache[path] = intro
            if intro is not None and any(i.name == name for i in intro.interfaces):
                return self._bus.get_proxy_object(name, path, intro)
            if attempt < tries - 1:
                await asyncio.sleep(0.3)
        raise RuntimeError(f"Не удалось получить интерфейс {name} по пути {path}")

    async def _manager_iface(self):
        return (await self._get_proxy(BUS_NAME, MGR_PATH)).get_interface(BUS_NAME)

    async def _session_iface(self, session_path: str):
        return (await self._get_proxy(BUS_NAME, session_path)).get_interface(BUS_NAME)

    async def new_tunnel(self, config_path: str) -> str:
        log.debug("NewTunnel(%s)", config_path)
        iface = await self._manager_iface()
        path = await iface.call_new_tunnel(config_path)
        log.debug("NewTunnel -> %s", path)
        return path

    async def fetch_available(self) -> list[str]:
        iface = await self._manager_iface()
        paths = await iface.call_fetch_available_sessions()
        log.debug("FetchAvailableSessions -> %s", paths)
        return paths

    async def get_status(self, session_path: str) -> tuple[int, int, str]:
        return await (await self._session_iface(session_path)).get_status()

    async def get_stats(self, session_path: str) -> dict[str, int]:
        return await (await self._session_iface(session_path)).get_statistics()

    async def get_device_name(self, session_path: str) -> str:
        return await (await self._session_iface(session_path)).get_device_name()

    async def get_props(self, session_path: str) -> dict:
        iface = await self._session_iface(session_path)
        return {
            "config_name": await iface.get_config_name(),
            "device_name": await iface.get_device_name(),
            "owner": await iface.get_owner(),
            "backend_pid": await iface.get_backend_pid(),
        }

    async def fetch_auth_request(self, session_path: str) -> AuthRequest | None:
        iface = await self._session_iface(session_path)
        try:
            groups = await iface.call_user_input_queue_get_type_group()
        except Exception as e:  # noqa: BLE001
            log.debug("auth: нет запроса (groups: %s)", e)
            return None
        elements: list[tuple[int, int, int, str, str, bool]] = []
        for group, typ in groups:
            idx = 0
            while True:
                try:
                    elements.append(await iface.call_user_input_queue_fetch(group, typ, idx))
                    idx += 1
                except Exception:
                    break
        if not elements:
            return None
        req = AuthRequest(session_path, await iface.get_config_name(), elements)
        log.debug("auth request %s: %s", session_path, [e[3] for e in elements])
        return req

    async def provide_input(self, session_path: str, group: int, typ: int, idx: int, value: str) -> None:
        log.debug("UserInputProvide(%s, g=%d t=%d i=%d, len=%d)",
                  session_path, group, typ, idx, len(value))
        iface = await self._session_iface(session_path)
        await iface.call_user_input_provide(group, typ, idx, value)

    async def connect(self, session_path: str) -> None:
        log.debug("Connect(%s)", session_path)
        await (await self._session_iface(session_path)).call_connect()

    async def disconnect(self, session_path: str) -> None:
        log.debug("Disconnect(%s)", session_path)
        await (await self._session_iface(session_path)).call_disconnect()

    async def restart(self, session_path: str) -> None:
        log.debug("Restart(%s)", session_path)
        await (await self._session_iface(session_path)).call_restart()

    async def pause(self, session_path: str) -> None:
        await (await self._session_iface(session_path)).call_pause()

    async def resume(self, session_path: str) -> None:
        await (await self._session_iface(session_path)).call_resume()


class ConfigDBusClient:
    """D-Bus net.openvpn.v3.configuration: поиск путей конфигов по имени."""

    def __init__(self, bus):
        self._bus = bus

    async def _manager_iface(self):
        intro = await self._bus.introspect(CFG_BUS_NAME, CFG_MGR_PATH)
        proxy = self._bus.get_proxy_object(CFG_BUS_NAME, CFG_MGR_PATH, intro)
        return proxy.get_interface(CFG_BUS_NAME)

    async def lookup(self, name: str) -> list[str]:
        return await (await self._manager_iface()).call_lookup_config_name(name)

    async def fetch(self, path: str) -> str:
        """Текст профиля конфига (метод Fetch на объекте, возвращает s)."""
        proxy = self._bus.get_proxy_object(
            CFG_BUS_NAME, path, await self._bus.introspect(CFG_BUS_NAME, path)
        )
        iface = proxy.get_interface(CFG_BUS_NAME)
        return await iface.call_fetch()

    async def fetch_all(self) -> list[str]:
        return await (await self._manager_iface()).call_fetch_available_configs()

    async def remove(self, path: str) -> None:
        """Удаление конфига через D-Bus Remove (надёжнее, чем CLI --config-path)."""
        proxy = self._bus.get_proxy_object(
            CFG_BUS_NAME, path, await self._bus.introspect(CFG_BUS_NAME, path)
        )
        iface = proxy.get_interface(CFG_BUS_NAME)
        await iface.call_remove()
