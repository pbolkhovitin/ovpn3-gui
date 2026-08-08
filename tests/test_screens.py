import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog

from ovpn_gui.models import ConfigInfo, ConnectionState
from ovpn_gui.ui.main_window import MainWindow
from ovpn_gui.ui.screens import (
    AppearanceScreen,
    CertificatesScreen,
    EditProfileScreen,
    HomeScreen,
    LogScreen,
    ProxiesScreen,
    ReadyScreen,
    SettingsScreen,
)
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


def test_ready_edit_emits(qapp):
    screen = ReadyScreen()
    emitted = []
    screen.editRequested.connect(lambda: emitted.append(1))
    screen._edit_btn.click()
    assert emitted == [1]
    screen.deleteLater()


def test_edit_parses_profile(qapp):
    screen = EditProfileScreen()
    text = (
        "remote client.signal.lc 11597 udp\n"
        "<auth-user-pass>\nmyuser\nmysecret\n</auth-user-pass>\n"
        "cipher AES-128-CBC\n"
    )
    screen.set_profile(text, "bolhovitin_p", "/net/openvpn/v3/configuration/1")
    assert screen.current_name() == "bolhovitin_p"
    assert screen.current_host() == "client.signal.lc"
    assert screen.current_username() == "myuser"
    assert screen._id_field.text() == "/net/openvpn/v3/configuration/1"
    screen.deleteLater()


def test_edit_save_emits(qapp):
    screen = EditProfileScreen()
    screen.set_profile("remote client.signal.lc 11597 udp", "cfg", "/p")
    screen._name_edit.setText("new-name")
    screen._password_edit.setText("pass")
    saved = []
    screen.saveRequested.connect(lambda n, p: saved.append((n, p)))
    screen._save_btn.click()
    assert saved == [("new-name", "pass")]
    screen.deleteLater()


def test_edit_delete_confirms(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    screen = EditProfileScreen()
    screen.set_profile("remote host.example 1194 udp", "cfg", "/p")
    deleted = []
    screen.deleteRequested.connect(lambda n: deleted.append(n))
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes)
    )
    screen._delete_btn.click()
    assert deleted == ["cfg"]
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


def test_empty_screen_title_and_state(qapp):
    proxies = ProxiesScreen()
    assert proxies.title == "Proxies"
    assert proxies._state_label.text() == "No proxies found"
    certs = CertificatesScreen()
    assert certs.title == "Certificates & Tokens"
    assert certs._state_label.text() == "No external certificates found"
    proxies.deleteLater()
    certs.deleteLater()


def test_empty_screen_fab_emits(qapp):
    screen = ProxiesScreen()
    clicks = []
    screen.fabClicked.connect(lambda: clicks.append(1))
    screen._fab.click()
    assert clicks == [1]
    screen.deleteLater()


def test_settings_device_id_generated(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    screen = SettingsScreen()
    did = screen.device_id()
    assert did
    assert screen.device_id() == did
    assert screen._device_field.text() == did
    screen.deleteLater()


def test_settings_appearance_navigates(qapp):
    screen = SettingsScreen()
    requests = []
    screen.openScreenRequested.connect(requests.append)
    screen._appearance_btn.click()
    assert requests == ["appearance"]
    screen.deleteLater()


def test_mainwindow_registers_screens(qapp):
    win = MainWindow()
    for name in ("proxies", "certificates", "settings"):
        assert name in win._screens
    win.push("settings")
    assert win.current_screen_name() == "settings"
    win.deleteLater()


def test_appearance_selects_theme(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from ovpn_gui import settings

    screen = AppearanceScreen()
    emitted = []
    screen.themeChanged.connect(emitted.append)
    QTest.mouseClick(screen._cards["dark"], Qt.LeftButton)
    assert screen.selected_theme() == "dark"
    assert settings.theme() == "dark"
    assert emitted == ["dark"]
    assert "#10121D" in QApplication.instance().styleSheet()
    screen.deleteLater()


def test_appearance_initial_from_settings(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from ovpn_gui import settings

    settings.set_theme("light")
    screen = AppearanceScreen()
    assert screen.selected_theme() == "light"
    assert "#1E5AD0" in screen._cards["light"].styleSheet()
    screen.deleteLater()


def test_appearance_toggle_confirm(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from ovpn_gui import settings

    screen = AppearanceScreen()
    assert not settings.confirm_disconnect()
    screen._toggle.click()
    assert settings.confirm_disconnect()
    screen._toggle.click()
    assert not settings.confirm_disconnect()
    screen.deleteLater()


def test_log_loads_tail(qapp, tmp_path):
    log_file = tmp_path / "ovpn3-gui.log"
    log_file.write_text("\n".join(f"line {i}" for i in range(600)) + "\n")
    screen = LogScreen(log_path=log_file)
    screen._reload()
    text = screen._log.toPlainText()
    assert text
    assert "line 599" in text
    screen.deleteLater()


def test_log_pause_toggles(qapp, tmp_path):
    log_file = tmp_path / "ovpn3-gui.log"
    log_file.write_text("one\n")
    screen = LogScreen(log_path=log_file)
    screen._reload()
    assert screen._log.toPlainText() == "one"

    screen._pause_btn.click()
    assert screen._paused
    assert screen._pause_btn.text() == "Resume"

    with log_file.open("a") as fh:
        fh.write("two\n")
    screen._on_file_changed()
    assert "two" not in screen._log.toPlainText()

    screen._pause_btn.click()
    assert not screen._paused
    assert screen._pause_btn.text() == "Pause"
    screen._reload()
    assert "two" in screen._log.toPlainText()
    screen.deleteLater()


def test_log_clear(qapp, tmp_path):
    log_file = tmp_path / "ovpn3-gui.log"
    log_file.write_text("some log\n")
    screen = LogScreen(log_path=log_file)
    screen._reload()
    assert screen._log.toPlainText()
    screen._clear_btn.click()
    assert screen._log.toPlainText() == ""
    screen.deleteLater()


def test_log_export(qapp, tmp_path, monkeypatch):
    log_file = tmp_path / "ovpn3-gui.log"
    log_file.write_text("export me\n")
    dst = tmp_path / "export.log"
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(dst), ""))
    )
    screen = LogScreen(log_path=log_file)
    screen._export_btn.click()
    assert dst.exists()
    assert dst.read_text() == "export me\n"
    screen.deleteLater()


def test_mainwindow_help_opens_logs(qapp):
    win = MainWindow()
    win._header.helpClicked.emit()
    assert win.current_screen_name() == "log"
    win.deleteLater()
