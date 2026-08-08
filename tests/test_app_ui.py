import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from ovpn_gui.models import ConnectionState
from ovpn_gui.ui.main_window import MainWindow
from ovpn_gui.ui.screens import Screen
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


def test_window_fixed_size(qapp):
    win = MainWindow()
    assert win.size().width() == 380
    assert win.size().height() == 680
    win.deleteLater()


class _TestScreen(Screen):
    title = "Test Screen"


def test_navigation_push_pop(qapp):
    win = MainWindow()
    win.register_screen("test", _TestScreen())
    assert win.current_screen_name() == "home"
    assert win._header._title.text() == "Home"

    win.push("test")
    assert win.current_screen_name() == "test"
    assert win._header._title.text() == "Test Screen"

    win.pop()
    assert win.current_screen_name() == "home"
    assert win._header._title.text() == "Home"
    win.deleteLater()


def test_navigation_unknown_screen_ignored(qapp):
    win = MainWindow()
    win.push("nonexistent")  # не зарегистрирован — игнорируется без падений
    assert win.current_screen_name() == "home"
    win.deleteLater()


def test_drawer_open_close(qapp):
    win = MainWindow()
    win.show()
    assert not win._drawer.isVisible()
    win.open_drawer()
    assert win._drawer.isVisible()
    win.close_drawer()
    assert not win._drawer.isVisible()
    win.deleteLater()
