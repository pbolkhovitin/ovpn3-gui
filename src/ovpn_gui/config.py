"""Параметры и константы приложения.

Значения зафиксированы решениями grill-сессии (см. docs/superpowers/plans/2026-08-08-ovpn3-gui.md).
"""
from pathlib import Path

# Статус/статистика — опрос D-Bus properties (D2): первичны машинные коды `status`.
STATUS_POLL_MS = 1000
STATS_POLL_MS = 5000

# DCO-ускорение ядра по умолчанию выключено (D4): модуль ovpn-dco отсутствует на целевой системе.
DCO_DEFAULT = False

# Автозапуск (D9): скрипт ставится в user-site ~/.local/bin.
AUTOSTART_DIR = Path.home() / ".config" / "autostart"
AUTOSTART_DESKTOP = AUTOSTART_DIR / "openvpn3-gui.desktop"
AUTOSTART_EXEC = Path.home() / ".local" / "bin" / "ovpn3-gui"

# Single-instance (D5).
LOCK_FILE = Path.home() / ".cache" / "ovpn3-gui.lock"
SOCKET_NAME = "ovpn3-gui"

# Лог для отладки.
LOG_FILE = Path.home() / ".cache" / "ovpn3-gui.log"
