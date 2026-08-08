from dataclasses import dataclass, field
from enum import Enum


class ConnectionState(Enum):
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    DISCONNECTING = "DISCONNECTING"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    ERROR = "ERROR"

    @classmethod
    def from_str(cls, s: str) -> "ConnectionState":
        try:
            return cls(s.strip().upper())
        except ValueError:
            return cls.ERROR


@dataclass
class ConfigInfo:
    name: str
    last_used: str | None = None


@dataclass
class SessionInfo:
    path: str
    name: str
    state: ConnectionState = ConnectionState.DISCONNECTED
    device: str = ""
    detail: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if isinstance(self.state, str):
            self.state = ConnectionState.from_str(self.state)
