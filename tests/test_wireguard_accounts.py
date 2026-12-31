import sqlite3
import time
import unittest
from lib.accounts import initialize, create_account, change_account
from lib.database import initialize_all
from lib.wireguard_accounts import register_wireguard_peer, active_wireguard_peers, desired_wireguard_peers

class WireGuardPeerRegistryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        initialize_all(self.db)
        self.expiry = int(time.time()) + 3600
        create_account(self.db, "alice", "wireguard", "premium", self.expiry)

    def tearDown(self):
        self.db.close()

    def test_peer_registration_is_stable(self):
        key = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        first = register_wireguard_peer(self.db, "alice", key, "10.83.0.2")
        self.assertEqual(register_wireguard_peer(self.db, "alice", key, "10.83.0.2"), first)
        self.assertEqual(first, (key, "10.83.0.2"))

    def test_only_enabled_unexpired_peers_are_selected(self):
        key = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        register_wireguard_peer(self.db, "alice", key, "10.83.0.2")
        self.assertEqual(active_wireguard_peers(self.db), [])
        change_account(self.db, "alice", "activate")
        self.assertEqual(desired_wireguard_peers(self.db)[0]["address"], "10.83.0.2")
        change_account(self.db, "alice", "deactivate")
        self.assertEqual(active_wireguard_peers(self.db), [])

    def test_delete_cascades_peer_registry(self):
        key = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        register_wireguard_peer(self.db, "alice", key, "10.83.0.2")
        change_account(self.db, "alice", "delete")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM wireguard_peers").fetchone()[0], 0)

    def test_rejects_wrong_protocol_and_duplicate_address(self):
        create_account(self.db, "bob", "vmess", "premium", self.expiry)
        key1 = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        key2 = "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE="
        with self.assertRaises(ValueError):
            register_wireguard_peer(self.db, "bob", key1, "10.83.0.3")
        register_wireguard_peer(self.db, "alice", key1, "10.83.0.2")
        create_account(self.db, "carol", "wireguard", "premium", self.expiry)
        with self.assertRaises(sqlite3.IntegrityError):
            register_wireguard_peer(self.db, "carol", key2, "10.83.0.2")

if __name__ == "__main__":
    unittest.main()
