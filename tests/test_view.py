"""View-only behavior: public data, no secrets, notify only on movement."""

import os
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from eth_watch.activity import history_row, show_balance
from eth_watch.book import add_entry, list_entries, remove_entry
from eth_watch.cli import main
from eth_watch.errors import WatchError
from eth_watch.policy import SECRET_MESSAGE, keccak256, parse_address, reject_secret
from eth_watch.watch import check_once

ADDRESS = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"  # EIP-55 example


class PublicDataTests(unittest.TestCase):
    def test_keccak_and_checksum(self):
        self.assertEqual(
            keccak256(b"").hex(), "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
        )
        self.assertEqual(len(keccak256(b"a" * 200)), 32)
        self.assertEqual(parse_address(ADDRESS.lower()), ADDRESS)
        with self.assertRaises(WatchError):
            parse_address(ADDRESS[:-1] + "D")

    def test_secrets_are_refused_without_being_repeated(self):
        for sample in (" ".join(["alpha"] * 12), "a1" * 32, "0x" + "b2" * 32, "xprv" + "B" * 40):
            with self.assertRaises(WatchError) as caught:
                reject_secret(sample)
            self.assertEqual(str(caught.exception), SECRET_MESSAGE)
        stderr = StringIO()
        with patch("sys.stderr", stderr):
            self.assertEqual(main(["add", "label", "0x" + "c3" * 32]), 1)
        self.assertNotIn("c3c3", stderr.getvalue())

    def test_add_list_remove_mode_600(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            add_entry(home, "savings", ADDRESS)
            self.assertEqual((home / "wallets.json").stat().st_mode & 0o777, 0o600)
            self.assertEqual(home.stat().st_mode & 0o777, 0o700)
            remove_entry(home, "savings")
            self.assertEqual(list_entries(home), [])

    def test_cached_balance_does_not_use_the_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "cache.json").write_text(
                '{"as_of":1700000000,"usd_per_eth":2000,"npr_per_usd":140,'
                '"wallets":{"savings":{"confirmed_wei":1000000000000000000,"pending_wei":0}}}'
            )
            with patch("eth_watch.activity.sync_all") as sync_all, patch("sys.stdout", StringIO()):
                text = show_balance(home, True)
            sync_all.assert_not_called()
            self.assertIn("Total:  1.00000000 ETH (1000000000000000000 wei)", text)
            self.assertIn("USD:  $2000.00 = 280,000.00 NPR", text)

    def test_history_direction(self):
        tx = {"from": "0xabc", "to": ADDRESS.lower(), "value": "5", "blockNumber": "1", "hash": "0x1"}
        self.assertEqual(history_row(tx, ADDRESS)["direction"], "received")
        self.assertEqual(history_row({**tx, "from": ADDRESS, "to": "0xabc"}, ADDRESS)["direction"], "sent")
        self.assertEqual(history_row({**tx, "isError": "1"}, ADDRESS)["amount_wei"], 0)

    def test_watch_notifies_only_when_ether_moves(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, notes = Path(tmp), []

            def run(wei):
                payload = {"wallets": {"s": {"confirmed_wei": wei, "pending_wei": 0}}}
                with patch("eth_watch.watch.sync_all", return_value=payload):
                    return check_once(home, notifier=lambda delta: notes.append(delta) or True)

            self.assertIn("will not notify", run(10))
            self.assertIn("No ether moved", run(10))
            self.assertIn("notification", run(7))
            self.assertEqual(notes, [-3])

    def test_transactions_accepts_a_dash_number(self):
        with patch("eth_watch.cli.show_history", return_value="") as show:
            self.assertEqual(main(["transactions", "--2"]), 0)
        self.assertEqual(show.call_args.args[1], 2)

    def test_source_has_no_send_path(self):
        root = Path(__file__).resolve().parents[1] / "eth_watch"
        text = "\n".join(path.read_text() for path in root.glob("*.py"))
        for banned in ("eth_send", "eth_sign", "personal_", "Mnemonic", "getpass", "sendRawTransaction"):
            self.assertNotIn(banned, text)


if __name__ == "__main__":
    unittest.main()
