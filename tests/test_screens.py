import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from ovpn_gui.models import ConfigInfo, ConnectionState
from ovpn_gui.ui.screens import ReadyScreen


@pytest.fixture(scope="module", autouse=True)
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_ready_shows_profile(qapp):
    screen = ReadyScreen()
    screen.on_configs([
        ConfigInfo("vpn-a", "2026-08-08 10:00:00"),
        ConfigInfo("vpn-b"),
    ])
    assert screen._heading.text() == "Ready to connect"
    assert screen._title_label.text() == "vpn-a"
    assert not screen._card.isHidden()
    assert screen._connect_btn.isEnabled()
    screen.deleteLater()


def test_ready_no_configs_disables_button(qapp):
    screen = ReadyScreen()
    screen.on_configs([])
    assert screen._card.isHidden()
    assert not screen._connect_btn.isEnabled()
    screen.deleteLater()


def test_ready_state_changes_button(qapp):
    screen = ReadyScreen()
    screen.on_configs([ConfigInfo("vpn-a")])
    screen.on_state("vpn-a", ConnectionState.CONNECTED)
    assert screen._connect_btn.text() == "Disconnect"
    assert screen._dot._color.name() == "#2ea043"  # зелёный
    assert screen._device_label.text() == "Подключено"
    screen.on_state("vpn-a", ConnectionState.DISCONNECTED)
    assert screen._connect_btn.text() == "Connect"
    screen.deleteLater()


def test_ready_click_emits(qapp):
    screen = ReadyScreen()
    screen.on_configs([ConfigInfo("vpn-a")])
    connects = []
    disconnects = []
    screen.connectClicked.connect(lambda: connects.append(1))
    screen.disconnectClicked.connect(lambda: disconnects.append(1))

    screen._connect_btn.click()
    assert connects == [1]
    assert disconnects == []

    screen.on_state("vpn-a", ConnectionState.CONNECTED)
    screen._connect_btn.click()
    assert disconnects == [1]
    screen.deleteLater()


def test_ready_switch_profile_emits(qapp):
    screen = ReadyScreen()
    emitted = []
    screen.switchProfileRequested.connect(lambda: emitted.append(1))
    screen._switch_btn.click()
    assert emitted == [1]
    screen.deleteLater()


def test_ready_device_ip_line(qapp):
    screen = ReadyScreen()
    screen.on_configs([ConfigInfo("vpn-a")])
    screen.on_state("vpn-a", ConnectionState.CONNECTED)
    screen.on_device("vpn-a", "tun0")
    screen.on_ip("vpn-a", "10.8.0.2")
    assert screen._device_label.text() == "Подключено · tun0 · 10.8.0.2"
    screen.on_state("vpn-a", ConnectionState.DISCONNECTED)
    assert screen._device_label.text() == "tun0 · 10.8.0.2"
    screen.deleteLater()
