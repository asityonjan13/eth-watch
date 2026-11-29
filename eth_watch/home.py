"""Public wallet files in ~/.eth-watch. Files are mode 600."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eth_watch.errors import WatchError

FILE_MODE = 0o600
DIR_MODE = 0o700


def install_root() -> Path:
    return Path(__file__).resolve().parents[1]


def watch_home() -> Path:
    override = os.environ.get("ETH_WATCH_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".eth-watch"


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, DIR_MODE)


def ensure_home(home: Path | None = None) -> Path:
    root = home or watch_home()
    ensure_dir(root)
    return root


def write_private(path: Path, data: bytes) -> None:
    ensure_dir(path.parent)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, FILE_MODE)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.chmod(path, FILE_MODE)


def read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WatchError(f"Could not read {path.name}.") from exc


def write_json(path: Path, payload) -> None:
    write_private(path, (json.dumps(payload, indent=2) + "\n").encode())
