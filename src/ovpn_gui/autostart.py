"""Автозапуск приложения: ~/.config/autostart/openvpn3-gui.desktop (D9)."""

from __future__ import annotations

from .config import AUTOSTART_DESKTOP, AUTOSTART_EXEC

_DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=OpenVPN3 GUI
Comment=OpenVPN3 tray client
Exec={exec} --autostart
Terminal=false
X-GNOME-Autostart-enabled=true
"""


def is_autostart_enabled() -> bool:
    return AUTOSTART_DESKTOP.exists()


def set_autostart(enabled: bool) -> None:
    if enabled:
        AUTOSTART_DESKTOP.parent.mkdir(parents=True, exist_ok=True)
        AUTOSTART_DESKTOP.write_text(
            _DESKTOP_ENTRY.format(exec=AUTOSTART_EXEC), encoding="utf-8"
        )
    else:
        AUTOSTART_DESKTOP.unlink(missing_ok=True)
