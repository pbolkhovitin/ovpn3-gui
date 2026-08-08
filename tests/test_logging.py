import logging

from ovpn_gui import config
from ovpn_gui.app import setup_logging


def test_setup_logging_writes_to_file(tmp_path, monkeypatch):
    log_file = tmp_path / "gui.log"
    setup_logging(debug=False, log_file=log_file)

    logger = logging.getLogger("ovpn_gui")
    assert any(h.baseFilename == str(log_file) for h in logger.handlers
               if hasattr(h, "baseFilename"))

    logging.getLogger("ovpn_gui").info("test-marker-line")
    for h in logger.handlers:
        if hasattr(h, "flush"):
            h.flush()
    assert "test-marker-line" in log_file.read_text(encoding="utf-8")


def test_setup_logging_default_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_FILE", tmp_path / "ovpn3-gui.log")
    setup_logging(debug=True)
    logger = logging.getLogger("ovpn_gui")
    assert any(h.baseFilename == str(tmp_path / "ovpn3-gui.log") for h in logger.handlers
               if hasattr(h, "baseFilename"))
