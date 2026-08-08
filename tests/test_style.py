import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from ovpn_gui.ui.style import DARK, LIGHT, apply_theme, build_qss

REQUIRED_KEYS = {"bg", "card", "element", "primary", "text", "text2", "muted", "error", "border"}


@pytest.fixture(scope="module", autouse=True)
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app

def test_dark_palette_has_all_tokens():
    assert REQUIRED_KEYS <= set(DARK)
    assert DARK["primary"] == "#1E5AD0"
    assert DARK["bg"] == "#10121D"

def test_light_palette_has_all_tokens():
    assert REQUIRED_KEYS <= set(LIGHT)
    assert LIGHT["primary"] == "#0F6CBD"

def test_build_qss_contains_colors():
    qss = build_qss(DARK)
    assert "#10121D" in qss and "#1E5AD0" in qss

def test_build_qss_dark_differs_from_light():
    assert build_qss(DARK) != build_qss(LIGHT)


def test_style_apply_theme(qapp):
    apply_theme("dark")
    assert "#10121D" in QApplication.instance().styleSheet()
    apply_theme("light")
    assert "#FAFAFA" in QApplication.instance().styleSheet()
