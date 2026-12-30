import unittest
import sqlite3
from lib.ssh_lifecycle import lifecycle_plan
from lib.ssh_ownership import initialize_ownership, register_created_identity

class LifecycleTests(unittest.TestCase):
    def test_lifecycle(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize_ownership(db)
        db.execute("CREATE TABLE accounts(username, protocol, enabled, expires_at)")
        db.execute("INSERT INTO accounts VALUES ('alice','ssh',1,200)")
        identity = {"name":"msvpn_alice","uid":1001,"status":"policy-compatible"}
        register_created_identity(db, "alice", identity)
        self.assertEqual(lifecycle_plan(db,"alice",identity,"activate",now=100)["action"],"activate")
        with self.assertRaises(ValueError):
            lifecycle_plan(db,"alice",identity,"activate",now=200)
        for action in ("suspend","delete"):
            self.assertTrue(lifecycle_plan(db,"alice",identity,action)["requires_live_enforcement"])
