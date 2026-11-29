# Ethereum Manual App

This tool cannot send, sign, or hold any secret. It is a view-only watcher for Ethereum mainnet. It stores public 0x addresses, then reads balances, ERC-20 holdings and transactions.

ETH balances come from ethereum-rpc.publicnode.com (only `eth_getBalance`), with eth.blockscout.com as a fallback. Tokens and transactions come from eth.blockscout.com. The dollar price comes from CoinGecko and the rupee rate from open.er-api.com.

In each new Terminal window (or add it to `~/.zshrc`):

```sh
export PATH="/path/to/eth-watch/bin:$PATH"
```

## Setup

For the background check, edit the paths in `macos/com.eth-watch.balance.plist`, copy it to `~/Library/LaunchAgents/`, then run `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.eth-watch.balance.plist`. Create `~/.eth-watch/` first so the log can be written.

## Commands

```sh
eth add savings 0x...
eth list
eth remove savings
eth sync
eth balance
eth balance --cached
eth transactions --2
eth watch
```

A background check runs every 3 minutes (`macos/com.eth-watch.balance.plist`). The balance already on this Mac does not alert you. After that, when ETH arrives or leaves, macOS shows a notification and does not open a Terminal window. Gas paid by one of your addresses counts as ETH leaving. A price change or a token transfer does not alert you.

Only actively traded ERC-20 tokens are shown, so airdropped spam is hidden.

A private key, seed phrase or xprv is refused. Do not type one into this tool.

## Files

Public data is stored in `~/.eth-watch/`, mode 700. Every file inside it is mode 600: `wallets.json`, `cache.json`, `watch.json`, `watch.log`.

## Tests

```sh
python3 -m unittest discover -s tests
```
