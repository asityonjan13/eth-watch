"""Show a cached or freshly read mainnet balance and transactions."""

from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from eth_watch.book import list_entries
from eth_watch.errors import WatchError
from eth_watch.home import ensure_home, read_json, write_json
from eth_watch.http import API, ether_price_usd, get_json, rpc_balance, usd_to_npr
from eth_watch.policy import format_eth, format_npr, format_usd

HISTORY_LIMIT = 100
# A token is shown only if it is actively traded. Airdropped spam often has a made-up price.
MIN_MARKET_CAP = 1_000_000
MIN_DAY_VOLUME = 100_000
_PURPLE = "\033[38;5;105m"
_GREEN = "\033[32m"
_RESET = "\033[0m"


def cache_path(home: Path) -> Path:
    return home / "cache.json"


def load_cache(home: Path) -> dict | None:
    payload = read_json(cache_path(ensure_home(home)), None)
    if payload is None:
        return None
    if not isinstance(payload, dict) or "wallets" not in payload or "as_of" not in payload:
        raise WatchError("Could not read cache.json.")
    return payload


def sync_all(home: Path) -> dict:
    """Refresh the cache. This does not prompt and only reads from the network."""
    root = ensure_home(home)
    entries = list_entries(root)
    if not entries:
        raise WatchError("No public wallets yet. Use: eth add <label> <0x-address>")
    try:
        old = (load_cache(root) or {}).get("wallets") or {}
    except WatchError:
        old = {}
    wallets = {}
    for entry in entries:
        print(f"Syncing {entry['label']}...")
        wallets[entry["label"]] = _sync_address(entry["value"], old.get(entry["label"]) or {})
    payload = {
        "as_of": int(time.time()),
        "usd_per_eth": ether_price_usd(),
        "npr_per_usd": usd_to_npr(),
        "wallets": wallets,
    }
    write_json(cache_path(root), payload)
    return payload


def _sync_address(address: str, previous: dict) -> dict:
    """The balance must be fresh. Tokens and history fall back to the saved copy."""
    try:
        confirmed = rpc_balance(address, "latest")
        pending = rpc_balance(address, "pending") - confirmed
    except WatchError:
        data = get_json(f"{API}?module=account&action=balance&address={address}")
        try:
            confirmed, pending = int(data["result"]), 0
        except (KeyError, TypeError, ValueError):
            raise WatchError("Could not read the balance.") from None
    same = previous.get("address") == address
    item = {"address": address, "confirmed_wei": confirmed, "pending_wei": pending}
    for key, read in (("tokens", _tokens), ("transactions", _history)):
        try:
            item[key] = read(address)
        except WatchError as exc:
            print(f"warning: {exc} Keeping the saved {key}.", file=sys.stderr)
            item[key] = list(previous.get(key) or []) if same else []
    return item


def _tokens(address: str) -> list[dict]:
    data = get_json(f"{API}/v2/addresses/{address}/token-balances")
    if not isinstance(data, list):
        raise WatchError("Blockscout returned unexpected token balances.")
    rows = []
    for item in data:
        token = item.get("token") or {}
        if token.get("type") != "ERC-20" or token.get("reputation") not in (None, "ok"):
            continue
        try:
            rate = Decimal(str(token["exchange_rate"]))
            cap = Decimal(str(token["circulating_market_cap"]))
            volume = Decimal(str(token["volume_24h"]))
            amount = Decimal(item["value"]) / (Decimal(10) ** int(token.get("decimals") or 0))
        except Exception:
            continue
        usd = amount * rate
        if cap < MIN_MARKET_CAP or volume < MIN_DAY_VOLUME or usd < Decimal("0.01"):
            continue
        rows.append({"symbol": str(token.get("symbol") or "?")[:12], "amount": float(amount), "usd": float(usd)})
    return sorted(rows, key=lambda row: row["usd"], reverse=True)


def _history(address: str) -> list[dict]:
    rows = []
    for action in ("txlist", "txlistinternal"):
        data = get_json(
            f"{API}?module=account&action={action}&address={address}"
            f"&sort=desc&page=1&offset={HISTORY_LIMIT}"
        )
        found = data.get("result") if isinstance(data, dict) else None
        if not isinstance(found, list):
            raise WatchError("Blockscout returned unexpected transactions.")
        for tx in found:
            row = history_row(tx, address, internal=action == "txlistinternal")
            if row:
                rows.append(row)
    rows.sort(key=lambda row: row["height"], reverse=True)
    return rows[:HISTORY_LIMIT]


def history_row(tx: dict, address: str, internal: bool = False) -> dict | None:
    sender = str(tx.get("from") or "")
    receiver = str(tx.get("to") or tx.get("contractAddress") or "")
    mine_out = sender.lower() == address.lower()
    mine_in = receiver.lower() == address.lower()
    failed = str(tx.get("isError") or "0") == "1"
    value = 0 if failed else int(tx.get("value") or 0)
    if internal and value == 0:
        return None
    direction = "moved" if (mine_out and mine_in) or value == 0 else "sent" if mine_out else "received"
    fee = None
    if mine_out and not internal and tx.get("gasUsed") and tx.get("gasPrice"):
        fee = int(tx["gasUsed"]) * int(tx["gasPrice"])
    height = int(tx.get("blockNumber") or 0)
    return {
        "when": _when(int(tx.get("timeStamp") or 0)),
        "where": f"block {height}" + (" failed" if failed else ""),
        "height": height,
        "direction": direction,
        "amount_wei": value,
        "fee_wei": fee,
        "txid": str(tx.get("hash") or tx.get("transactionHash") or ""),
        "sender": sender,
        "receiver": receiver,
    }


def show_balance(home: Path, cached: bool) -> str:
    if cached:
        payload = load_cache(home)
        if payload is None:
            raise WatchError("No cached balance. Run eth sync.")
    else:
        payload = sync_all(home)
    text = format_balance(payload, color=sys.stdout.isatty())
    print(text)
    return text


def show_history(home: Path, number: int) -> str:
    if number < 1 or number > HISTORY_LIMIT:
        raise WatchError("number must be from 1 to 100")
    payload = load_cache(home)
    if payload is None:
        payload = sync_all(home)
    text = format_history(payload, number)
    print(text)
    return text


def format_balance(payload: dict, color: bool = False) -> str:
    lines = [f"Time:  {_when(payload['as_of'])}"]
    confirmed = 0
    pending = 0
    price = payload.get("usd_per_eth")
    npr_per_usd = payload.get("npr_per_usd")
    single = len(payload["wallets"]) == 1
    for label, item in payload["wallets"].items():
        item_confirmed = int(item["confirmed_wei"])
        item_pending = int(item["pending_wei"])
        confirmed += item_confirmed
        pending += item_pending
        if not single:
            if lines[-1] != "":
                lines.append("")
            lines.append(label)
        lines.extend(_amount_lines(item_confirmed, item_pending, price, npr_per_usd, color))
        for token in item.get("tokens") or []:
            lines.append(f"  {token['symbol']}:  {token['amount']:,.4f} (${token['usd']:,.2f})")
    if not single:
        lines.append("")
        lines.append("total")
        lines.extend(_amount_lines(confirmed, pending, price, npr_per_usd, color))
    return "\n".join(lines)


def format_history(payload: dict, limit: int) -> str:
    lines = []
    found = False
    for label, item in payload["wallets"].items():
        rows = list(item.get("transactions") or [])[:limit]
        if lines:
            lines.append("")
        title = label[:1].upper() + label[1:]
        lines.append(f"Time:  {_when(payload['as_of'])}  {title}: {len(rows)} transaction(s)")
        for row in rows:
            found = True
            lines.append("")
            lines.append(
                f"{row['when']}  {row['where']}  {row['direction']}  {format_eth(row['amount_wei'])}"
            )
            if row.get("fee_wei") is not None:
                lines.append(f"fee: {format_eth(row['fee_wei'])}")
            received = row.get("direction") == "received"
            address = row.get("sender" if received else "receiver") or ""
            if address:
                lines.append(("From:" if received else "To:") + address)
            lines.append(f"https://eth.blockscout.com/tx/{row['txid']}")
    if not found:
        lines.append("")
        lines.append("No transactions found.")
    return "\n".join(lines)


def _amount_lines(confirmed: int, pending: int, usd_per_eth, npr_per_usd, color: bool) -> list[str]:
    total = confirmed + pending
    lines = [
        f"  Confirmed:  {_paint(format_eth(confirmed), _PURPLE, color)} ({confirmed} wei)",
        f"  Pending:  {_paint(format_eth(pending), _PURPLE, color)} ({pending} wei)",
        f"  Total:  {_paint(format_eth(total), _PURPLE, color)} ({total} wei)",
    ]
    if usd_per_eth is not None:
        usd = _paint(format_usd(total, usd_per_eth), _GREEN, color)
        if npr_per_usd is not None:
            usd = f"{usd} = {_paint(format_npr(total, usd_per_eth, npr_per_usd), _GREEN, color)}"
        lines.append(f"  USD:  {usd}")
    return lines


def _paint(text: str, code: str, color: bool) -> str:
    return f"{code}{text}{_RESET}" if color else text


def _when(timestamp: int) -> str:
    return datetime.fromtimestamp(int(timestamp), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
