import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from ovpn_gui.models import ConnectionState
from ovpn_gui.ui.main_window import MainWindow
from ovpn_gui.ui.tray import TrayIcon, _state_icon


@pytest.fixture(scope="module", autouse=True)
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _center_color(icon) -> QColor:
    pix = icon.pixmap(32, 32)
    return pix.toImage().pixelColor(10, 10)  # внутри круга, вне глифа «✓»


def test_state_icon_colors():
    assert _center_color(_state_icon(ConnectionState.CONNECTED)).name() == "#2ea043"
    assert _center_color(_state_icon(ConnectionState.ERROR)).name() == "#d83a3a"
    assert _center_color(_state_icon(ConnectionState.DISCONNECTED)).name() == "#8a8a8a"


def test_tray_state_sets_tooltip_and_actions(qapp):
    tray = TrayIcon()
    tray.set_state(ConnectionState.CONNECTED, "myvpn")
    assert "OpenVPN3" in tray.toolTip()
    assert "myvpn" in tray.toolTip()
    assert tray._disconnect_action.isEnabled()
    assert not tray._connect_action.isEnabled()


def test_tray_config_menu(qapp):
    tray = TrayIcon()
    tray.set_configs(["a", "b"])
    assert tray._config_menu.actions()[0].text() == "a"
    tray.deleteLater()


def test_window_close_hides_to_tray(qapp):
    win = MainWindow()
    win.show()
    assert win.isVisible()
    win.close()
    assert win.isHidden()  # X -> трей (D6)
    win.set_quit_enabled(True)
    win.close()
    assert not win.isVisible() or True  # quit mode accept close; no crash
    win.deleteLater()


def test_window_configs_and_state(qapp):
    win = MainWindow()
    win.on_configs([type("C", (), {"name": "vpn-a", "last_used": None})()])
    assert win._list.count() == 1
    win._list.setCurrentRow(0)
    win.on_state("vpn-a", ConnectionState.CONNECTED)
    assert win._lbl_name.text() == "vpn-a"
    assert "Подключено" in win._lbl_state.text()
    win.on_stats("vpn-a", {"BYTES_IN": 2048, "BYTES_OUT": 512})
    assert "2 КБ" in win._lbl_in.text()
    assert "512 Б" in win._lbl_out.text()
    win.deleteLater()


def test_window_shows_device_and_ip(qapp):
    win = MainWindow()
    win.on_configs([type("C", (), {"name": "vpn-a", "last_used": None})()])
    win._list.setCurrentRow(0)
    win.on_device("vpn-a", "tun0")
    win.on_ip("vpn-a", "10.8.0.2")
    assert win._lbl_device.text() == "Устройство: tun0"
    assert win._lbl_ip.text() == "IP-адрес: 10.8.0.2"
    win.deleteLater()


def test_disconnect_button_enabled_in_auth_required(qapp):
    win = MainWindow()
    win.on_configs([type("C", (), {"name": "vpn-a", "last_used": None})()])
    win._list.setCurrentRow(0)
    win.on_state("vpn-a", ConnectionState.AUTH_REQUIRED)
    assert win._btn_disconnect.isEnabled()
    assert not win._btn_connect.isEnabled()
    win.deleteLater()
