from ovpn_gui.models import ConnectionState, SessionInfo


def test_state_transitions_are_valid():
    s = SessionInfo(path="/x", name="n", state="CONNECTING")
    assert s.state is ConnectionState.CONNECTING


def test_parse_unknown_state_falls_back_to_error():
    s = SessionInfo(path="/x", name="n", state="BOGUS")
    assert s.state is ConnectionState.ERROR


def test_state_from_str_roundtrip():
    assert ConnectionState.from_str(" connected ") is ConnectionState.CONNECTED
    assert ConnectionState.from_str("connected") is ConnectionState.CONNECTED
