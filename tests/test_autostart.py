from ovpn_gui import autostart


def test_autostart_toggle(tmp_path, monkeypatch):
    desktop = tmp_path / "openvpn3-gui.desktop"
    exec_path = tmp_path / "bin" / "ovpn3-gui"
    monkeypatch.setattr(autostart, "AUTOSTART_DESKTOP", desktop)
    monkeypatch.setattr(autostart, "AUTOSTART_EXEC", exec_path)

    assert not autostart.is_autostart_enabled()

    autostart.set_autostart(True)
    assert autostart.is_autostart_enabled()
    content = desktop.read_text(encoding="utf-8")
    assert "--autostart" in content
    assert "X-GNOME-Autostart-enabled=true" in content

    autostart.set_autostart(False)
    assert not autostart.is_autostart_enabled()
    assert not desktop.exists()
