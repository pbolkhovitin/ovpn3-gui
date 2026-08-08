import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog

from ovpn_gui.models import ConfigInfo, ConnectionState
from ovpn_gui.ui.main_window import MainWindow
from ovpn_gui.ui.screens import HomeScreen, ReadyScreen
from ovpn_gui.ui.switch_profile_sheet import SwitchProfileSheet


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


def test_home_continue_shows_stub_message(qapp):
    screen = HomeScreen()
    assert screen._message.isHidden()
    screen._continue_btn.click()
    assert not screen._message.isHidden()
    assert "не поддерживается" in screen._message.text()
    screen.deleteLater()


def test_home_upload_emits_import(qapp, monkeypatch):
    screen = HomeScreen()
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("/tmp/x.ovpn", ""))
    )
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("vpn-a", True))
    )
    imported = []
    screen.importRequested.connect(lambda path, name: imported.append((path, name)))
    screen._upload_btn.click()
    assert imported == [("/tmp/x.ovpn", "vpn-a")]
    screen.deleteLater()


def test_sheet_lists_and_selects(qapp):
    sheet = SwitchProfileSheet()
    sheet.set_profiles([ConfigInfo("a"), ConfigInfo("b")], active="a")
    radios = [sheet._list_layout.itemAt(i).widget() for i in range(sheet._list_layout.count())]
    assert [r.text() for r in radios] == ["a", "b"]
    assert radios[0].isChecked()
    selected = []
    sheet.profileSelected.connect(lambda n: selected.append(n))
    radios[1].setChecked(True)
    sheet._select_btn.click()
    assert selected == ["b"]
    sheet.deleteLater()


def test_mainwindow_opens_switch_sheet(qapp):
    win = MainWindow()
    win.show()
    win.open_switch_profile([ConfigInfo("a")], "a")
    assert win._sheet.isVisible()
    assert win._backdrop_sheet.isVisible()
    selected = []
    win.switchProfileSelected.connect(lambda n: selected.append(n))
    win._sheet._select_btn.click()
    assert selected == ["a"]
    assert not win._sheet.isVisible()  # выбор закрывает sheet
    win.close_switch_profile()
    assert not win._backdrop_sheet.isVisible()
    win.deleteLater()
