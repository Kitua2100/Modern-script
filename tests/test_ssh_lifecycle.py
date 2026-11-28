import unittest
import sqlite3
import base64
import struct
from lib.ssh_credentials import validate_ed25519_key
from lib.ssh_lifecycle import lifecycle_plan
from lib.ssh_ownership import initialize_ownership, register_created_identity

class LifecycleTests(unittest.TestCase):
    def test_key(self):
        blob = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + bytes(range(32))
        key = "ssh-ed25519 " + base64.b64encode(blob).decode()
        self.assertEqual(validate_ed25519_key(key + " comment")[0], key)
        for invalid in ("ssh-ed25519 AAAA", key + "\n" + key, "command=x " + key):
            with self.assertRaises(ValueError):
                validate_ed25519_key(invalid)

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
