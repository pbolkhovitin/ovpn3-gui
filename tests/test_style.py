import pytest

from ovpn_gui.ui.style import DARK, LIGHT, build_qss

REQUIRED_KEYS = {"bg", "card", "element", "primary", "text", "text2", "muted", "error", "border"}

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
