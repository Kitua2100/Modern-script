import sqlite3
import time
import unittest
from lib.accounts import create_account, change_account
from lib.database import initialize_all
from lib.shadowsocks_accounts import ensure_shadowsocks_credential, active_shadowsocks_clients, all_shadowsocks_accounts

class ShadowsocksAccountTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        initialize_all(self.db)
        self.expiry = int(time.time()) + 3600
        create_account(self.db, "alice", "shadowsocks", "premium", self.expiry)

    def tearDown(self):
        self.db.close()

    def test_credentials_are_stable_and_ports_unique(self):
        first = ensure_shadowsocks_credential(self.db, "alice")
        self.assertEqual(ensure_shadowsocks_credential(self.db, "alice"), first)
        create_account(self.db, "bob", "shadowsocks", "premium", self.expiry)
        second = ensure_shadowsocks_credential(self.db, "bob")
        self.assertNotEqual(first[0], second[0])
        self.assertNotEqual(first[1], second[1])
        self.assertTrue(20000 <= first[1] <= 29999)

    def test_only_active_unexpired_credentials_are_selected(self):
        ensure_shadowsocks_credential(self.db, "alice")
        self.assertEqual(active_shadowsocks_clients(self.db), [])
        change_account(self.db, "alice", "activate")
        self.assertEqual(len(active_shadowsocks_clients(self.db)), 1)
        self.assertEqual(len(all_shadowsocks_accounts(self.db)), 1)
        change_account(self.db, "alice", "deactivate")
        self.assertEqual(active_shadowsocks_clients(self.db), [])

    def test_delete_cascades_credentials(self):
        ensure_shadowsocks_credential(self.db, "alice")
        change_account(self.db, "alice", "delete")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM shadowsocks_credentials").fetchone()[0], 0)

    def test_wrong_protocol_rejected(self):
        create_account(self.db, "bob", "vmess", "premium", self.expiry)
        with self.assertRaises(ValueError):
            ensure_shadowsocks_credential(self.db, "bob")

if __name__ == "__main__":
    unittest.main()
