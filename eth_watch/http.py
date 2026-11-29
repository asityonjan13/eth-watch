"""Read-only HTTP. GETs from Blockscout and two price sources, plus one read-only RPC method."""

from __future__ import annotations

import json
import os
import ssl
import urllib.request

from eth_watch.errors import WatchError

API = "https://eth.blockscout.com/api"
RPC = "https://ethereum-rpc.publicnode.com"
_PRICE_URL = "https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd"
_USD_NPR_URL = "https://open.er-api.com/v6/latest/USD"


def get_json(url: str):
    if not (url.startswith(API + "?") or url.startswith(API + "/")):
        raise WatchError("Refusing a request outside eth.blockscout.com.")
    return _json(url, None, "eth.blockscout.com")


def rpc_balance(address: str, tag: str) -> int:
    """eth_getBalance is the only RPC method this tool knows."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [address, tag]}
    data = _json(RPC, json.dumps(body).encode(), "the Ethereum RPC")
    try:
        return int(data["result"], 16)
    except (KeyError, TypeError, ValueError):
        raise WatchError("The Ethereum RPC returned an unexpected balance.") from None


def ether_price_usd() -> float | None:
    try:
        return float(_json(_PRICE_URL, None, "CoinGecko")["ethereum"]["usd"])
    except (WatchError, TypeError, ValueError, KeyError):
        pass
    try:
        return float(get_json(API + "/v2/stats")["coin_price"])
    except (WatchError, TypeError, ValueError, KeyError):
        return None


def usd_to_npr() -> float | None:
    """Rupees per one US dollar. None when the rate cannot be read."""
    try:
        rate = float(_json(_USD_NPR_URL, None, "the rupee rate source")["rates"]["NPR"])
    except (WatchError, TypeError, ValueError, KeyError):
        return None
    return rate if rate > 0 else None


def _json(url: str, body: bytes | None, source: str):
    headers = {"User-Agent": "eth-view/1.0", "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    cafile = "/etc/ssl/cert.pem" if os.path.exists("/etc/ssl/cert.pem") else None
    context = ssl.create_default_context(cafile=cafile)
    for attempt in (1, 2):
        try:
            request = urllib.request.Request(url, data=body, headers=headers)
            with urllib.request.urlopen(request, timeout=20, context=context) as response:
                return json.loads(response.read().decode())
        except Exception:
            if attempt == 2:
                raise WatchError(f"Could not read from {source}.") from None
