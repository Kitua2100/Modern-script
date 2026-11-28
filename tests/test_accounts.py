import sqlite3
import time
import unittest
from lib.accounts import initialize, create_account, list_accounts, change_account, expire_accounts, search_accounts

class AccountsTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        initialize(self.db)

    def tearDown(self):
        self.db.close()

    def test_new_account_disabled(self):
        create_account(self.db, "alice", "ssh", "premium", int(time.time()) + 3600)
        self.assertEqual(list_accounts(self.db)[0][-1], "disabled")

    def test_invalid_username(self):
        with self.assertRaises(ValueError):
            create_account(self.db, "../bad", "ssh", "trial", int(time.time()) + 60)

    def test_expired_creation_rejected(self):
        with self.assertRaises(ValueError):
            create_account(self.db, "alice", "ssh", "premium", 1)

    def test_duplicate_rejected(self):
        args = ("alice", "ssh", "premium", int(time.time()) + 3600)
        create_account(self.db, *args)
        with self.assertRaises(sqlite3.IntegrityError):
            create_account(self.db, *args)

    def test_lifecycle(self):
        expiry = int(time.time()) + 3600
        create_account(self.db, "alice", "ssh", "premium", expiry)
        change_account(self.db, "alice", "activate")
        self.assertEqual(list_accounts(self.db)[0][-1], "enabled (metadata only)")
        change_account(self.db, "alice", "deactivate")
        change_account(self.db, "alice", "renew", expiry + 3600)
        self.assertEqual(search_accounts(self.db, "ALI")[0][3], expiry + 3600)
        change_account(self.db, "alice", "delete")
        self.assertEqual(list_accounts(self.db), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM account_audit").fetchone()[0], 4)

    def test_expiry(self):
        create_account(self.db, "alice", "ssh", "trial", int(time.time()) + 60)
        change_account(self.db, "alice", "activate")
        with self.db:
            self.db.execute("UPDATE accounts SET expires_at=1")
        self.assertEqual(expire_accounts(self.db), 1)
        self.assertEqual(expire_accounts(self.db), 0)
        with self.assertRaises(ValueError):
            change_account(self.db, "alice", "activate")
