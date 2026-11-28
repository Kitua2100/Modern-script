import sqlite3
import time
import unittest
from lib.accounts import initialize, create_account, list_accounts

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
