from unittest.mock import patch

from ovpn_gui.cli import OpenVPN3Cli, OpenVPN3Error

HEADER = (
    "Configuration Name" + " " * 42 + "Last used\n"
    + "------------------------------------------------------------------------------\n"
)


def test_list_configs_parses_rows():
    out = (
        HEADER
        + "complete-vpn".ljust(60) + "-\n"
        + "!! test-vpn".ljust(60) + "-\n"
        + "test-auth".ljust(60) + "2026-08-08 14:12:00\n"
        + "------------------------------------------------------------------------------\n"
    )
    with patch("ovpn_gui.cli.run_cmd", return_value=(out, "")):
        cfgs = OpenVPN3Cli().list_configs()
    assert [c.name for c in cfgs] == ["complete-vpn", "test-vpn", "test-auth"]
    assert cfgs[0].last_used is None
    assert cfgs[2].last_used == "2026-08-08 14:12:00"


def test_list_configs_empty():
    out = HEADER + "------------------------------------------------------------------------------\n"
    with patch("ovpn_gui.cli.run_cmd", return_value=(out, "")):
        assert OpenVPN3Cli().list_configs() == []


def test_list_configs_non_table_output_returns_empty():
    out = "No configurations available\n"
    with patch("ovpn_gui.cli.run_cmd", return_value=(out, "")):
        assert OpenVPN3Cli().list_configs() == []


def test_import_config_calls_cli():
    with patch("ovpn_gui.cli.run_cmd", return_value=("", "")) as rc:
        OpenVPN3Cli().import_config("/tmp/a.ovpn", "myvpn")
    args = rc.call_args.args[0]
    assert args[:2] == ["config-import", "--config"]
    assert "--persistent" in args
    assert "--name" in args and args[args.index("--name") + 1] == "myvpn"


def test_remove_config_calls_cli():
    with patch("ovpn_gui.cli.run_cmd", return_value=("", "")) as rc:
        OpenVPN3Cli().remove_config("myvpn")
    assert rc.call_args.args[0] == ["config-remove", "--config", "myvpn", "--force"]


def test_error_raises():
    with patch(
        "ovpn_gui.cli.run_cmd",
        side_effect=OpenVPN3Error(1, "boom", "some error"),
    ):
        try:
            OpenVPN3Cli().remove_config("x")
            assert False, "should raise"
        except OpenVPN3Error as e:
            assert "boom" in str(e)
            assert e.stderr == "some error"
