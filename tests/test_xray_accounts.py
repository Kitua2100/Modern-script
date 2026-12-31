import sqlite3
import time
import unittest

from lib.accounts import initialize, create_account, change_account
from lib.xray_accounts import (
    initialize_xray_accounts,
    ensure_xray_credential,
    active_xray_clients,
    desired_xray_clients,
)


class XrayAccountTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys=ON")
        initialize(self.db)
        initialize_xray_accounts(self.db)
        self.expiry = int(time.time()) + 3600

    def tearDown(self):
        self.db.close()

    def add_account(self, username, protocol, expiry=None):
        create_account(
            self.db, username, protocol, "premium",
            self.expiry if expiry is None else expiry,
        )

    def test_credentials_are_stable_and_protocol_scoped(self):
        for username, protocol in (("alice", "vless"), ("bob", "trojan")):
            self.add_account(username, protocol)
            first = ensure_xray_credential(self.db, username)
            self.assertEqual(ensure_xray_credential(self.db, username), first)
            row = self.db.execute(
                "SELECT protocol, credential FROM xray_credentials WHERE username=?",
                (username,),
            ).fetchone()
            self.assertEqual(row, (protocol, first))
        self.assertNotEqual(
            ensure_xray_credential(self.db, "alice"),
            ensure_xray_credential(self.db, "bob"),
        )

    def test_only_enabled_unexpired_credentials_are_selected(self):
        self.add_account("alice", "vless")
        self.add_account("bob", "trojan")
        self.add_account("carol", "vless")
        for username in ("alice", "bob", "carol"):
            ensure_xray_credential(self.db, username)
        change_account(self.db, "alice", "activate")
        change_account(self.db, "carol", "activate")
        self.db.execute("UPDATE accounts SET expires_at=? WHERE username=?", (int(time.time()) - 1, "carol"))

        self.assertEqual(
            [name for name, _ in active_xray_clients(self.db, "vless")],
            ["alice"],
        )
        self.assertEqual(active_xray_clients(self.db, "trojan"), [])
        desired = desired_xray_clients(self.db)
        self.assertEqual(list(desired), ["vless", "trojan"])
        self.assertEqual(list(desired["vless"]), ["alice"])
        self.assertEqual(desired["trojan"], {})

    def test_deactivation_and_deletion_remove_desired_access(self):
        self.add_account("alice", "vless")
        ensure_xray_credential(self.db, "alice")
        change_account(self.db, "alice", "activate")
        self.assertEqual(len(active_xray_clients(self.db, "vless")), 1)
        change_account(self.db, "alice", "deactivate")
        self.assertEqual(active_xray_clients(self.db, "vless"), [])
        change_account(self.db, "alice", "delete")
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM xray_credentials").fetchone()[0],
            0,
        )

    def test_rejects_wrong_protocol_and_unknown_user(self):
        self.add_account("alice", "vmess")
        with self.assertRaises(ValueError):
            ensure_xray_credential(self.db, "alice")
        with self.assertRaises(ValueError):
            ensure_xray_credential(self.db, "missing")
        with self.assertRaises(ValueError):
            active_xray_clients(self.db, "shadowsocks")


if __name__ == "__main__":
    unittest.main()
