"""View-only command line. It cannot send, sign, or hold a secret."""

from __future__ import annotations

import argparse
import sys

from eth_watch.activity import show_balance, show_history, sync_all, format_balance
from eth_watch.watch import check_once
from eth_watch.book import add_entry, list_entries, remove_entry
from eth_watch.errors import WatchError
from eth_watch.home import install_root, watch_home
from eth_watch.policy import SECRET_MESSAGE, reject_secret


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if _contains_secret(args):
            raise WatchError(SECRET_MESSAGE)
        if not args or args[0] in {"-h", "--help", "help"}:
            print(_help())
            return 0
        command, rest = args[0], args[1:]
        if command == "balance":
            return _balance(rest)
        if command == "transactions":
            return _transactions(rest)
        if command == "sync":
            return _sync(rest)
        if command == "add":
            return _add(rest)
        if command == "remove":
            return _remove(rest)
        if command == "list":
            return _list(rest)
        if command == "watch":
            return _watch(rest)
        raise WatchError(f"unknown command {command!r}. {_help()}")
    except WatchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("cancelled", file=sys.stderr)
        return 1


def _help() -> str:
    root = install_root()
    return f"""Usage: eth <command>

Ethereum Manual App

This tool cannot send, sign, or hold any secret.

export PATH="{root}/bin:$PATH"

  eth balance
  eth balance --cached
  eth transactions --2
  eth sync
  eth add <label> <0x-address>
  eth remove <label>
  eth list
  eth watch

Public data is stored in ~/.eth-watch/ with file mode 600.
eth balance syncs from public Ethereum endpoints, then shows the holdings.
eth balance --cached shows the saved copy and does not use the network.
eth watch checks every 3 minutes. When ETH arrives or leaves, macOS shows a notification. It does not open a Terminal window.
"""


def _balance(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="eth balance")
    parser.add_argument("--cached", action="store_true")
    parsed = parser.parse_args(argv)
    show_balance(watch_home(), parsed.cached)
    return 0


def _transactions(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="eth transactions")
    parser.add_argument("--number", type=int, default=20)
    normalized = []
    for arg in argv:
        if arg.startswith("--") and arg[2:].isdigit():
            normalized.extend(["--number", arg[2:]])
        else:
            normalized.append(arg)
    parsed = parser.parse_args(normalized)
    show_history(watch_home(), parsed.number)
    return 0


def _sync(argv: list[str]) -> int:
    argparse.ArgumentParser(prog="eth sync").parse_args(argv)
    payload = sync_all(watch_home())
    print(format_balance(payload, color=sys.stdout.isatty()))
    return 0


def _add(argv: list[str]) -> int:
    if len(argv) != 2:
        raise WatchError("usage: eth add <label> <0x-address>")
    add_entry(watch_home(), argv[0], argv[1])
    print(f"Added {argv[0]}.")
    return 0


def _remove(argv: list[str]) -> int:
    if len(argv) != 1:
        raise WatchError("usage: eth remove <label>")
    remove_entry(watch_home(), argv[0])
    print(f"Removed {argv[0]}.")
    return 0


def _watch(argv: list[str]) -> int:
    argparse.ArgumentParser(prog="eth watch").parse_args(argv)
    print(check_once(watch_home()))
    return 0


def _list(argv: list[str]) -> int:
    argparse.ArgumentParser(prog="eth list").parse_args(argv)
    entries = list_entries(watch_home())
    if not entries:
        print("No public wallets yet.")
        return 0
    for item in entries:
        print(f"{item['label']}  {item['kind']}  {item['value']}")
    return 0


def _contains_secret(args: list[str]) -> bool:
    if not args:
        return False
    try:
        reject_secret(" ".join(args))
    except WatchError:
        return True
    return False


if __name__ == "__main__":
    sys.exit(main())
