from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import tempfile
import traceback

from PySide6.QtCore import QObject, QRunnable, QSettings, QThreadPool, QTimer, Signal

from . import dbus_client as dbc
from .auth import AuthController
from .cli import OpenVPN3Cli
from .models import ConfigInfo, ConnectionState

log = logging.getLogger(__name__)

# minor (major=2 Connection) -> ConnectionState
_MINOR_TO_STATE = {
    dbc.MINOR_AUTH: ConnectionState.AUTH_REQUIRED,
    dbc.MINOR_INIT: ConnectionState.CONNECTING,
    dbc.MINOR_CONNECTING: ConnectionState.CONNECTING,
    dbc.MINOR_RECONNECTING: ConnectionState.CONNECTING,
    dbc.MINOR_RESUMING: ConnectionState.CONNECTING,
    dbc.MINOR_CONNECTED: ConnectionState.CONNECTED,
    dbc.MINOR_DISCONNECTING: ConnectionState.DISCONNECTING,
    dbc.MINOR_DISCONNECTED: ConnectionState.DISCONNECTED,
    dbc.MINOR_PAUSED: ConnectionState.DISCONNECTED,
    dbc.MINOR_FAILED: ConnectionState.ERROR,
    dbc.MINOR_AUTH_FAILED: ConnectionState.ERROR,
}

_NOTIFY_TRANSITIONS = {
    ConnectionState.CONNECTED: ("Подключено", "VPN-подключение установлено"),
    ConnectionState.DISCONNECTED: ("Отключено", "VPN-подключение завершено"),
    ConnectionState.ERROR: ("Ошибка", "VPN-подключение завершилось ошибкой"),
    ConnectionState.AUTH_REQUIRED: ("Требуется авторизация", "Введите учётные данные"),
}


def _tun_ip(device: str) -> str:
    """IPv4-адрес tun-интерфейса (через `ip -4 -o addr show`)."""
    try:
        out = subprocess.run(
            ["ip", "-4", "-o", "addr", "show", "dev", device],
            capture_output=True, text=True, timeout=5,
        ).stdout
    except Exception:  # noqa: BLE001
        return ""
    for line in out.splitlines():
        parts = line.split()
        for i, part in enumerate(parts):
            if part == "inet" and i + 1 < len(parts):
                return parts[i + 1].split("/")[0]
    return ""


class _Closure(QRunnable):
    """Запуск блокирующей функции в QThreadPool; результат/ошибка через сигналы."""

    def __init__(self, fn, done, fail):
        super().__init__()
        self._fn, self._done, self._fail = fn, done, fail

    def run(self):
        try:
            result = self._fn()
        except Exception as e:  # noqa: BLE001
            log.warning("background op failed: %s", e)
            traceback.print_exc()
            self._fail(e)
            return
        self._done(result)


class ConnectionManager(QObject):
    """Конечный автомат подключений (весь внутренний стейт — только в GUI-потоке).

    Сессии: D-Bus (NewTunnel/Connect/Disconnect, опрос status раз в 1с). Конфиги:
    CLI (import/remove/list) в QThreadPool. Воркер-потоки эмитят внутренние
    сигналы; мутации выполняются в слотах GUI-потока.
    """

    stateChanged = Signal(str, object)      # (config_name, ConnectionState)
    statsUpdated = Signal(str, dict)        # (config_name, stats)
    deviceChanged = Signal(str, str)        # (config_name, device)
    ipChanged = Signal(str, str)            # (config_name, ip)
    configListChanged = Signal(list)        # list[ConfigInfo]
    notify = Signal(str, str, object)       # title, body, tray_role
    error = Signal(str)                     # user-facing error

    # внутренние сигналы воркеров (queued -> GUI-поток)
    _statusRx = Signal(str, int, int)       # name, major, minor
    _statsRx = Signal(str, dict)
    _deviceInfoRx = Signal(str, str, str)   # name, device, ip
    _connectRx = Signal(str, bool, str, str)  # name, ok, err, session_path
    _disconnectRx = Signal(str, bool)
    _controlRx = Signal(str, bool, str)     # name, ok, error
    _sessionGoneRx = Signal(str)            # name
    _authCheckRx = Signal(str, object)      # name, AuthRequest | None
    _configsRx = Signal(list)
    _configFailRx = Signal(str)

    def __init__(
        self,
        cli: OpenVPN3Cli,
        session_client: dbc.OpenVPN3SessionClient,
        config_client: dbc.ConfigDBusClient,
        thread,
        auth: AuthController,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._cli = cli
        self._dbus = session_client
        self._cfg = config_client
        self._thread = thread
        self._auth = auth

        self._configs: dict[str, ConfigInfo] = {}
        self._sessions: dict[str, str] = {}      # config_name -> session_path
        self._states: dict[str, ConnectionState] = {}
        self._pending_disconnect: set[str] = set()
        self._auth_pending: set[str] = set()     # конфиг ждёт ввода кредов
        self._connect_issued: set[str] = set()   # Connect() уже вызван

        self._pool = QThreadPool.globalInstance()

        self._auth_wait_retries = 5
        self._auth_wait_delay = 0.5

        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1_000)
        self._status_timer.timeout.connect(self.poll_status)
        self._status_timer.start()

        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(5_000)
        self._stats_timer.timeout.connect(self.poll_stats)
        self._stats_timer.start()

        self._statusRx.connect(self._on_status)
        self._statsRx.connect(self._emit_stats)
        self._deviceInfoRx.connect(self._on_device_info)
        self._connectRx.connect(self._on_connect_done)
        self._disconnectRx.connect(self._on_disconnect_done)
        self._controlRx.connect(self._on_control_done)
        self._sessionGoneRx.connect(self._on_session_gone)
        self._authCheckRx.connect(self._on_auth_check)
        self._configsRx.connect(self._on_configs)
        self._configFailRx.connect(lambda msg: self.error.emit(msg))
        self._auth.authSubmitted.connect(self._on_auth_submitted)

    # ---- статус ----
    def state(self, name: str) -> ConnectionState:
        return self._states.get(name, ConnectionState.DISCONNECTED)

    def poll_status(self) -> None:
        for name, path in list(self._sessions.items()):
            fut = self._thread.submit(self._dbus.get_status(path))
            fut.add_done_callback(lambda f, n=name: self._cb_status(n, f))

    def _cb_status(self, name: str, future) -> None:
        try:
            major, minor, _msg = future.result()
        except Exception as e:  # noqa: BLE001
            text = str(e)
            if "does not exist" in text or "not found" in text or "UnknownObject" in text:
                self._sessionGoneRx.emit(name)  # сессия удалена (обрыв/ошибка)
            else:
                log.warning("status poll failed for %s: %s", name, e)
            return
        self._statusRx.emit(name, major, minor)

    def _on_session_gone(self, name: str) -> None:
        if name not in self._sessions:
            return
        log.info("сессия %s удалена (обрыв/ошибка)", name)
        self._sessions.pop(name, None)
        self._forget(name)
        if self._states.get(name) not in (None, ConnectionState.DISCONNECTED):
            self._states[name] = ConnectionState.DISCONNECTED
            self.stateChanged.emit(name, ConnectionState.DISCONNECTED)
            self.notify.emit("Отключено", f"{name}: VPN-подключение завершено", "Message")

    def _forget(self, name: str) -> None:
        """Сброс одноразового per-session состояния (позволяет повторный Connect())."""
        self._pending_disconnect.discard(name)
        self._auth_pending.discard(name)
        self._connect_issued.discard(name)

    def _on_status(self, name: str, major: int, minor: int) -> None:
        new = _MINOR_TO_STATE.get(minor) if major == 2 else ConnectionState.ERROR
        if new is None:
            return
        if new == self._states.get(name):
            return
        log.info("статус %s: %s -> %s (major=%d minor=%d)",
                 name, self._states.get(name), new, major, minor)
        self._states[name] = new
        self.stateChanged.emit(name, new)
        if name in self._pending_disconnect and new in (
            ConnectionState.DISCONNECTED, ConnectionState.ERROR,
        ):
            self._pending_disconnect.discard(name)
        if new == ConnectionState.DISCONNECTED:
            self._forget(name)
        elif new == ConnectionState.CONNECTED:
            self._fetch_device_info(name)
        notify = _NOTIFY_TRANSITIONS.get(new)
        if notify:
            self.notify.emit(notify[0], f"{name}: {notify[1]}", "Message")
        # Safety-net: если auth-запрос появился после того, как очередь уже
        # проверялась (редкая гонка), всё равно поднимаем диалог.
        if new == ConnectionState.AUTH_REQUIRED and name not in self._auth_pending:
            self._auth_pending.add(name)
            self._auth.fetch(self._sessions.get(name, ""), name)

    def poll_stats(self) -> None:
        for name, path in list(self._sessions.items()):
            if self._states.get(name) is not ConnectionState.CONNECTED:
                continue
            fut = self._thread.submit(self._dbus.get_stats(path))
            fut.add_done_callback(lambda f, n=name: self._cb_stats(n, f))

    def _cb_stats(self, name: str, future) -> None:
        try:
            stats = future.result()
        except Exception as e:  # noqa: BLE001
            log.warning("stats poll failed for %s: %s", name, e)
            return
        self._statsRx.emit(name, stats)

    def _emit_stats(self, name: str, stats: dict) -> None:
        self.statsUpdated.emit(name, stats)

    # ---- устройство и IP (при CONNECTED) ----
    def _fetch_device_info(self, name: str) -> None:
        path = self._sessions.get(name)
        if path is None:
            return
        fut = self._thread.submit(self._device_info_coro(path))
        fut.add_done_callback(lambda f: self._cb_device_info(name, f))

    async def _device_info_coro(self, path: str) -> tuple[str, str]:
        device = await self._dbus.get_device_name(path)
        ip = await asyncio.to_thread(_tun_ip, device) if device else ""
        return device, ip

    def _cb_device_info(self, name: str, future) -> None:
        try:
            device, ip = future.result()
        except Exception as e:  # noqa: BLE001
            log.warning("device info failed for %s: %s", name, e)
            return
        self._deviceInfoRx.emit(name, device, ip)

    def _on_device_info(self, name: str, device: str, ip: str) -> None:
        if device:
            self.deviceChanged.emit(name, device)
        if ip:
            self.ipChanged.emit(name, ip)

    # ---- сессии ----
    def connect(self, name: str) -> None:
        if name in self._sessions:
            return
        log.info("подключение %s", name)
        fut = self._thread.submit(self._connect_coro(name))
        fut.add_done_callback(lambda f: self._cb_connect(name, f))

    async def _connect_coro(self, name: str) -> str:
        paths = await self._cfg.lookup(name)
        if not paths:
            raise RuntimeError(f"Конфиг «{name}» не найден")
        return await self._dbus.new_tunnel(paths[0])

    def _cb_connect(self, name: str, future) -> None:
        try:
            path = future.result()
            ok, err = True, ""
        except Exception as e:  # noqa: BLE001
            ok, err = False, str(e)
            path = ""
        self._connectRx.emit(name, ok, err, path)

    def _on_connect_done(self, name: str, ok: bool, err: str, path: str) -> None:
        if not ok:
            log.warning("подключение %s не удалось: %s", name, err)
            self.error.emit(f"Не удалось подключить «{name}»: {err}")
            return
        log.info("сессия %s создана: %s", name, path)
        self._sessions[name] = path
        self._states[name] = ConnectionState.CONNECTING
        self.stateChanged.emit(name, ConnectionState.CONNECTING)
        # После NewTunnel нужен явный Connect(); сначала проверяем, не требует ли
        # сессия кредов (NewTunnel -> [auth] -> Connect, как делает CLI).
        fut = self._thread.submit(self._check_auth_then_connect(path))
        fut.add_done_callback(lambda f: self._cb_auth_then_connect(name, f))

    async def _check_auth_then_connect(self, path: str):
        """Ждём auth-запрос; возвращает AuthRequest или None."""
        for _ in range(self._auth_wait_retries):
            req = await self._dbus.fetch_auth_request(path)
            if req is not None:
                return req
            await asyncio.sleep(self._auth_wait_delay)
        return None

    def _cb_auth_then_connect(self, name: str, future) -> None:
        try:
            req = future.result()
        except Exception as e:  # noqa: BLE001
            log.warning("проверка auth для %s не удалась: %s", name, e)
            req = None
        self._authCheckRx.emit(name, req)

    def _on_auth_check(self, name: str, req) -> None:
        if req is not None:
            self._auth_pending.add(name)
            self._auth.fetch(req.session_path, name)  # поднимет AuthDialog
        else:
            self._do_connect(name)

    def _do_connect(self, name: str) -> None:
        path = self._sessions.get(name)
        if path is None or name in self._connect_issued:
            return
        self._connect_issued.add(name)
        log.info("Connect(%s) %s", name, path)
        fut = self._thread.submit(self._dbus.connect(path))
        fut.add_done_callback(lambda f: self._cb_control(name, f))

    def disconnect(self, name: str) -> None:
        path = self._sessions.get(name)
        if path is None:
            return
        log.info("отключение %s", name)
        self._pending_disconnect.add(name)
        fut = self._thread.submit(self._dbus.disconnect(path))
        fut.add_done_callback(lambda f: self._cb_disconnect(name, f))

    def _cb_disconnect(self, name: str, future) -> None:
        ok = future.exception() is None
        self._disconnectRx.emit(name, ok)

    def _on_disconnect_done(self, name: str, ok: bool) -> None:
        if not ok:
            self._pending_disconnect.discard(name)
            self.error.emit(f"Не удалось отключить «{name}»")

    def restart(self, name: str) -> None:
        path = self._sessions.get(name)
        if path is None:
            return
        log.info("рестарт %s", name)
        fut = self._thread.submit(self._dbus.restart(path))
        fut.add_done_callback(lambda f: self._cb_control(name, f))

    def _cb_control(self, name: str, future) -> None:
        ok = future.exception() is None
        self._controlRx.emit(name, ok, str(future.exception()) if future.exception() else "")

    def _on_control_done(self, name: str, ok: bool, err: str) -> None:
        if not ok:
            self.error.emit(f"Ошибка при рестарте «{name}»: {err}")

    # ---- auth ----
    def _on_auth_submitted(self, session_path: str, ok: bool) -> None:
        name = next((n for n, p in self._sessions.items() if p == session_path), None)
        if name is not None:
            self._auth_pending.discard(name)
        if ok:
            if name is not None:
                self._do_connect(name)
        else:
            self.error.emit("Не удалось отправить учётные данные")

    # ---- конфиги (CLI в QThreadPool) ----
    def refresh_configs(self) -> None:
        self._pool.start(_Closure(
            self._cli.list_configs,
            lambda cfgs: self._configsRx.emit(cfgs),
            lambda e: self._configFailRx.emit(f"Не удалось получить список конфигов: {e}"),
        ))

    def _on_configs(self, cfgs: list[ConfigInfo]) -> None:
        self._configs = {c.name: c for c in cfgs}
        for name in list(self._sessions):
            if name not in self._configs:
                log.info("конфиг %s удалён — сессия сброшена", name)
                self._sessions.pop(name)
                self._states.pop(name, None)
                self._pending_disconnect.discard(name)
        log.debug("конфиги обновлены: %s", [c.name for c in cfgs])
        self.configListChanged.emit(cfgs)

    def import_config(self, path: str, name: str) -> None:
        log.info("импорт конфига %s из %s", name, path)
        self._pool.start(_Closure(
            lambda: self._import_sync(path, name),
            lambda _: self._configsRx.emit(self._cli.list_configs()),
            lambda e: self._configFailRx.emit(f"Импорт «{name}» не удался: {e}"),
        ))

    def _import_sync(self, path: str, name: str) -> None:
        # config-import с тем же именем плодит дубликаты -> удаляем копии по пути
        # (D-Bus Remove надёжнее CLI --config-path), затем импортируем (замена).
        for p in self._lookup_config_paths(name):
            self._remove_config_path_sync(p)
        self._cli.import_config(path, name)

    def remove_config(self, name: str) -> None:
        log.info("удаление конфига %s", name)
        self._pool.start(_Closure(
            lambda: self._remove_sync(name),
            lambda _: self._configsRx.emit(self._cli.list_configs()),
            lambda e: self._configFailRx.emit(f"Удаление «{name}» не удалось: {e}"),
        ))

    def _remove_sync(self, name: str) -> None:
        for p in self._lookup_config_paths(name):
            self._remove_config_path_sync(p)

    def rename_config(self, old: str, new: str) -> None:
        log.info("переименование конфига %s -> %s", old, new)
        self._pool.start(_Closure(
            lambda: self._rename_sync(old, new),
            lambda _: self._configsRx.emit(self._cli.list_configs()),
            lambda e: self._configFailRx.emit(f"Переименование «{old}» не удалось: {e}"),
        ))

    def _rename_sync(self, old: str, new: str) -> None:
        """Переименование: текст профиля -> temp-файл -> import под новым именем -> удалить старый.

        _import_sync уже удаляет существующие копии "new" перед импортом,
        поэтому дубликаты не появляются.
        """
        if new == old:
            return
        text = self.profile_text(old)
        fd, tmp = tempfile.mkstemp(prefix="ovpn-gui-", suffix=".ovpn", text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
            self._import_sync(tmp, new)
        finally:
            os.unlink(tmp)
        for p in self._lookup_config_paths(old):
            self._remove_config_path_sync(p)

    def profile_text(self, name: str) -> str:
        """Текст профиля по имени конфига (синхронно через D-Bus поток, timeout 10)."""
        paths = self._lookup_config_paths(name)
        if not paths:
            raise RuntimeError(f"Конфиг «{name}» не найден")
        fut = self._thread.submit(self._cfg.fetch(paths[0]))
        return fut.result(timeout=10)

    def _remove_config_path_sync(self, path: str) -> None:
        fut = self._thread.submit(self._cfg.remove(path))
        fut.result(timeout=10)

    def _lookup_config_paths(self, name: str) -> list[str]:
        fut = self._thread.submit(self._cfg.lookup(name))
        return fut.result(timeout=10)

    def session_path(self, name: str) -> str | None:
        return self._sessions.get(name)

    def config_path(self, name: str) -> str | None:
        """Первый D-Bus путь конфига по имени, или None, если конфиг не найден."""
        paths = self._lookup_config_paths(name)
        return paths[0] if paths else None

    def session_paths(self) -> dict[str, str]:
        return dict(self._sessions)

    # ---- активный профиль (D3) ----

    def active_profile(self) -> ConfigInfo | None:
        """Активный профиль: явный выбор (QSettings "active_profile"),
        иначе конфиг с last_used, иначе первый."""
        if not self._configs:
            return None
        settings = QSettings("ovpn3-gui", "ovpn3-gui")
        explicit = settings.value("active_profile")
        if explicit in self._configs:
            return self._configs[explicit]
        for cfg in self._configs.values():
            if cfg.last_used:
                return cfg
        return next(iter(self._configs.values()))

    def set_active_profile(self, name: str) -> None:
        """Сохранить явный выбор активного профиля в QSettings."""
        QSettings("ovpn3-gui", "ovpn3-gui").setValue("active_profile", name)
