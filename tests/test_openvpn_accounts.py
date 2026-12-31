import sqlite3
import time
import unittest
from lib.accounts import create_account, change_account
from lib.database import initialize_all
from lib.openvpn_accounts import issue_openvpn_credential, rotate_openvpn_credential, verify_openvpn_password, active_openvpn_credentials

class OpenVPNAccountTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        initialize_all(self.db)
        self.expiry = int(time.time()) + 3600
        create_account(self.db, "alice", "openvpn", "premium", self.expiry)

    def tearDown(self):
        self.db.close()

    def test_issue_and_verify(self):
        password = issue_openvpn_credential(self.db, "alice")
        change_account(self.db, "alice", "activate")
        self.assertTrue(verify_openvpn_password(self.db, "alice", password))
        self.assertFalse(verify_openvpn_password(self.db, "alice", "wrong-password"))
        row = self.db.execute("SELECT salt,password_hash FROM openvpn_credentials").fetchone()
        self.assertNotEqual(row[1].decode("latin1", errors="ignore"), password)
        self.assertEqual(len(row[0]), 16)

    def test_disabled_and_expired_accounts_are_denied(self):
        password = issue_openvpn_credential(self.db, "alice")
        change_account(self.db, "alice", "deactivate")
        self.assertFalse(verify_openvpn_password(self.db, "alice", password))
        change_account(self.db, "alice", "activate")
        self.db.execute("UPDATE accounts SET expires_at=? WHERE username=?", (int(time.time()) - 1, "alice"))
        self.assertFalse(verify_openvpn_password(self.db, "alice", password))
        self.assertEqual(active_openvpn_credentials(self.db), [])

    def test_rotate_invalidates_old_password(self):
        first = issue_openvpn_credential(self.db, "alice")
        change_account(self.db, "alice", "activate")
        second = rotate_openvpn_credential(self.db, "alice")
        self.assertNotEqual(first, second)
        self.assertFalse(verify_openvpn_password(self.db, "alice", first))
        self.assertTrue(verify_openvpn_password(self.db, "alice", second))

    def test_delete_cascades_credentials(self):
        issue_openvpn_credential(self.db, "alice")
        change_account(self.db, "alice", "delete")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM openvpn_credentials").fetchone()[0], 0)

if __name__ == "__main__":
    unittest.main()
