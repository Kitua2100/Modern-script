import sqlite3
import unittest
from lib.ssh_ownership import initialize_ownership, register_created_identity, require_owned_identity

class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize_ownership(self.db)
        self.identity = {"name": "msvpn_alice", "uid": 1001, "status": "policy-compatible"}

    def test_unregistered_rejected(self):
        with self.assertRaises(ValueError):
            require_owned_identity(self.db, "alice", self.identity)

    def test_registered(self):
        register_created_identity(self.db, "alice", self.identity)
        self.assertEqual(require_owned_identity(self.db, "alice", self.identity), "msvpn_alice")

    def test_changed_uid_rejected(self):
        register_created_identity(self.db, "alice", self.identity)
        with self.assertRaises(ValueError):
            require_owned_identity(self.db, "alice", dict(self.identity, uid=1002))
