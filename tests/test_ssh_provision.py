import sqlite3
import unittest
from unittest.mock import patch
from lib.ssh_provision import provision_locked

class ProvisionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE accounts(username,protocol,expires_at)")
        self.db.execute("INSERT INTO accounts VALUES (\'alice\',\'ssh\',4102444800)")
        self.db.commit()

    @patch("lib.ssh_provision.subprocess.run")
    def test_no_approval(self, run):
        with self.assertRaises(PermissionError):
            provision_locked(self.db, "alice")
        run.assert_not_called()

    @patch("lib.ssh_provision.subprocess.run")
    @patch("lib.ssh_provision.inspect_identity", return_value={"status": "conflict"})
    @patch("lib.ssh_provision.os.geteuid", return_value=0)
    def test_collision(self, uid, inspect, run):
        with self.assertRaises(ValueError):
            provision_locked(self.db, "alice", confirmed=True)
        run.assert_not_called()
