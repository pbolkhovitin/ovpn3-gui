from __future__ import annotations

import logging
import shlex
import subprocess

from .models import ConfigInfo

log = logging.getLogger("ovpn_gui.cli")


class OpenVPN3Error(RuntimeError):
    def __init__(self, code: int, cmd: str, stderr: str):
        super().__init__(f"openvpn3 [{code}] {cmd}: {stderr.strip()}")
        self.code = code
        self.cmd = cmd
        self.stderr = stderr


def run_cmd(args: list[str], timeout: float = 30.0) -> tuple[str, str]:
    cmd = " ".join(shlex.quote(a) for a in args)
    log.debug("openvpn3 %s", cmd)
    p = subprocess.run(
        ["openvpn3", *args], capture_output=True, text=True, timeout=timeout
    )
    if p.returncode != 0:
        log.warning("openvpn3 %s -> rc=%d stderr=%r", cmd, p.returncode, p.stderr[:500])
        raise OpenVPN3Error(
            p.returncode, " ".join(shlex.quote(a) for a in args), p.stderr
        )
    log.debug("openvpn3 %s -> rc=0", cmd)
    return p.stdout, p.stderr


class OpenVPN3Cli:
    """Управление конфигами через CLI.

    Сессии/аутентификация/статус — через D-Bus (см. dbus_client.py): CLI
    `session-start` блокируется на запросе кредов и удаляет сессию при выходе
    процесса, поэтому для сессий CLI не используется.
    """

    def import_config(self, path: str, name: str | None = None) -> None:
        args = ["config-import", "--config", path, "--persistent"]
        if name:
            args += ["--name", name]
        run_cmd(args)

    def remove_config(self, name: str) -> None:
        run_cmd(["config-remove", "--config", name, "--force"])

    def remove_config_by_path(self, path: str) -> None:
        run_cmd(["config-remove", "--config-path", path, "--force"])

    def list_configs(self) -> list[ConfigInfo]:
        out, _ = run_cmd(["configs-list"])
        return self._parse_configs(out)

    def _parse_configs(self, out: str) -> list[ConfigInfo]:
        lines = [line for line in out.splitlines() if line.strip()]
        if not lines or not lines[0].startswith("Configuration Name"):
            return []
        header = lines[0]
        name_end = header.index("Last used")
        result: list[ConfigInfo] = []
        for line in lines[2:]:
            if set(line) == {"-"}:
                continue
            name = line[:name_end].strip()
            if name.startswith("!!"):
                name = name[2:].strip()
            last_used = line[name_end:].strip()
            result.append(
                ConfigInfo(
                    name=name,
                    last_used=None if last_used in ("", "-") else last_used,
                )
            )
        return result
