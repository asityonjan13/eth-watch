"""Notice when ether moves and show a Mac notification."""

from __future__ import annotations

import subprocess
from pathlib import Path

from eth_watch.activity import sync_all
from eth_watch.errors import WatchError
from eth_watch.home import ensure_home, read_json, write_json
from eth_watch.policy import format_eth


def check_once(home: Path, notifier=None) -> str:
    """Read the wallet once. Notify only after the ETH amount changes."""
    root = ensure_home(home)
    payload = sync_all(root)
    current = _holdings(payload)
    path = root / "watch.json"
    previous = read_json(path, None)
    if not isinstance(previous, dict) or not isinstance(previous.get("holdings"), dict):
        write_json(path, {"holdings": current})
        return "Watching. The balance already here will not notify you."
    if previous["holdings"] == current:
        return "No ether moved."
    delta = _total(current) - _total(previous["holdings"])
    notify = notifier if notifier is not None else notify_movement
    if not notify(delta):
        raise WatchError("Could not show the notification.")
    write_json(path, {"holdings": current})
    return "Ether moved. Showed a notification."


def notify_movement(delta_wei: int) -> bool:
    if delta_wei > 0:
        title = "Ether arrived"
        body = f"+{format_eth(delta_wei)}"
    elif delta_wei < 0:
        title = "Ether left"
        body = format_eth(delta_wei)
    else:
        title = "Ether moved"
        body = "The wallet changed."
    script = (
        f'display notification "{body}" '
        f'with title "{title}" subtitle "Ethereum Manual App" sound name "Glass"'
    )
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def _holdings(payload: dict) -> dict:
    found = {}
    for label, item in (payload.get("wallets") or {}).items():
        found[str(label)] = {
            "confirmed_wei": int(item["confirmed_wei"]),
            "pending_wei": int(item["pending_wei"]),
        }
    return found


def _total(holdings: dict) -> int:
    total = 0
    for item in holdings.values():
        total += int(item["confirmed_wei"]) + int(item["pending_wei"])
    return total
