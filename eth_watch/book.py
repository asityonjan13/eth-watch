"""Labels for public addresses."""

from __future__ import annotations

from pathlib import Path

from eth_watch.errors import WatchError
from eth_watch.home import ensure_home, read_json, write_json
from eth_watch.policy import parse_address, parse_label, reject_secret


def book_path(home: Path) -> Path:
    return home / "wallets.json"


def load_entries(home: Path) -> list[dict]:
    data = read_json(book_path(ensure_home(home)), [])
    if not isinstance(data, list):
        raise WatchError("Could not read wallets.json.")
    return data


def add_entry(home: Path, label: str, value: str) -> None:
    reject_secret(f"{label} {value}")
    label = parse_label(label)
    address = parse_address(value.strip())
    root = ensure_home(home)
    entries = load_entries(root)
    if any(item["label"] == label for item in entries):
        raise WatchError("That label is already in the list.")
    if any(item["value"] == address for item in entries):
        raise WatchError("That address is already in the list.")
    entries.append({"label": label, "kind": "address", "value": address})
    write_json(book_path(root), entries)


def remove_entry(home: Path, label: str) -> None:
    label = parse_label(label)
    root = ensure_home(home)
    entries = load_entries(root)
    kept = [item for item in entries if item["label"] != label]
    if len(kept) == len(entries):
        raise WatchError("No entry has that label.")
    write_json(book_path(root), kept)


def list_entries(home: Path) -> list[dict]:
    return load_entries(ensure_home(home))
