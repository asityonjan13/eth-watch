"""Public-data checks. Nothing here can spend or sign."""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_DOWN

from eth_watch.errors import WatchError

WEI_PER_ETH = 10**18
SECRET_MESSAGE = (
    "Do not enter a seed phrase, private key, or password. "
    "This tool only stores a public 0x address."
)
PUBLIC_MESSAGE = "Only a 0x address (40 hex characters) can be stored."

_PRIVATE_MARKERS = ("xprv", "yprv", "zprv", "tprv", "uprv", "vprv")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
_ADDRESS = re.compile(r"^0x[0-9a-fA-F]{40}$")
_PRIVATE_KEY = re.compile(r"(0x)?[0-9a-fA-F]{64}")


def reject_secret(text: str) -> None:
    """Refuse secrets. The error must not repeat the text that was rejected."""
    tokens = text.split()
    for token in tokens:
        if any(marker in token.lower() for marker in _PRIVATE_MARKERS):
            raise WatchError(SECRET_MESSAGE)
        if _PRIVATE_KEY.fullmatch(token):
            raise WatchError(SECRET_MESSAGE)
    if len([token for token in tokens if token.isalpha()]) >= 12:
        raise WatchError(SECRET_MESSAGE)


def parse_label(text: str) -> str:
    reject_secret(text)
    if not _LABEL.fullmatch(text):
        raise WatchError("A label must be letters, numbers, underscore, or hyphen.")
    return text


def parse_address(text: str) -> str:
    """Return the EIP-55 form. A mixed-case address must pass its checksum."""
    reject_secret(text)
    if not _ADDRESS.fullmatch(text):
        raise WatchError(PUBLIC_MESSAGE)
    body = text[2:]
    canonical = to_checksum(body)
    mixed = body != body.lower() and body != body.upper()
    if mixed and canonical != text:
        raise WatchError("That 0x address failed its checksum.")
    return canonical


def to_checksum(body: str) -> str:
    low = body.lower()
    digest = keccak256(low.encode()).hex()
    return "0x" + "".join(c.upper() if int(h, 16) >= 8 else c for c, h in zip(low, digest))


def keccak256(data: bytes) -> bytes:
    """Ethereum's Keccak-256 (not the same padding as hashlib's sha3_256)."""
    rate, mask = 136, (1 << 64) - 1
    padded = bytearray(data) + bytearray(rate - len(data) % rate)
    padded[len(data)] ^= 0x01
    padded[-1] ^= 0x80
    state = [[0] * 5 for _ in range(5)]

    def rol(value, shift):
        shift %= 64
        return ((value << shift) | (value >> (64 - shift))) & mask

    for offset in range(0, len(padded), rate):
        for i in range(rate // 8):
            start = offset + 8 * i
            state[i % 5][i // 5] ^= int.from_bytes(padded[start : start + 8], "little")
        lfsr = 1
        for _round in range(24):
            c = [state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4] for x in range(5)]
            d = [c[(x - 1) % 5] ^ rol(c[(x + 1) % 5], 1) for x in range(5)]
            state = [[state[x][y] ^ d[x] for y in range(5)] for x in range(5)]
            x, y = 1, 0
            current = state[x][y]
            for t in range(24):
                x, y = y, (2 * x + 3 * y) % 5
                current, state[x][y] = state[x][y], rol(current, (t + 1) * (t + 2) // 2)
            for row in range(5):
                lane = [state[x][row] for x in range(5)]
                for x in range(5):
                    state[x][row] = lane[x] ^ (~lane[(x + 1) % 5] & lane[(x + 2) % 5] & mask)
            for j in range(7):
                lfsr = ((lfsr << 1) ^ ((lfsr >> 7) * 0x71)) % 256
                if lfsr & 2:
                    state[0][0] ^= 1 << ((1 << j) - 1)
    return b"".join(state[i % 5][i // 5].to_bytes(8, "little") for i in range(4))


def format_eth(wei: int) -> str:
    value = (Decimal(int(wei)) / Decimal(WEI_PER_ETH)).quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
    return f"{value:.8f} ETH"


def format_usd(wei: int, usd_per_eth: float) -> str:
    value = _usd_amount(wei, usd_per_eth)
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):.2f}"


def format_npr(wei: int, usd_per_eth: float, npr_per_usd: float) -> str:
    npr = (_usd_amount(wei, usd_per_eth) * Decimal(str(npr_per_usd))).quantize(Decimal("0.01"))
    sign = "-" if npr < 0 else ""
    return f"{sign}{abs(npr):,.2f} NPR"


def _usd_amount(wei: int, usd_per_eth: float) -> Decimal:
    value = (Decimal(int(wei)) / Decimal(WEI_PER_ETH)) * Decimal(str(usd_per_eth))
    return value.quantize(Decimal("0.01"))
