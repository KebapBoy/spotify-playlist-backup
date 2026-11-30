"""Settings from the environment (see .env.example) and the files in the data directory."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Self
from zoneinfo import ZoneInfo

PREFIX = "SPOTIFY_PLAYLIST_BACKUP_"


def env(name: str, default: str = "") -> str:
    return os.environ.get(PREFIX + name, default)


@dataclass(frozen=True)
class DataDir:
    """The data directory: config.yml (written by hand), the Spotify token and status.json."""

    path: Path

    @classmethod
    def from_env(cls) -> Self:
        return cls(Path(env("DATA_DIR", "/data")))

    @property
    def config(self) -> Path:
        return self.path / "config.yml"

    @property
    def status(self) -> Path:
        return self.path / "status.json"

    @property
    def token(self) -> Path:
        return self.path / ".spotify-token"


def timezone() -> ZoneInfo:
    return ZoneInfo(os.environ.get("TZ") or "Europe/Berlin")


def run_on_startup() -> bool:
    return env("RUN_ON_STARTUP", "false").lower() == "true"


def http_address() -> tuple[str, int]:
    """Where /healthz is served."""
    return env("HOST", "0.0.0.0"), int(env("PORT", "8000"))
