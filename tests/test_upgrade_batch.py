import os
import sqlite3
import tempfile
import unittest
from lib.backup import backup_database
from lib.expiry_plan import expired_ssh_accounts
from lib.ssh_config import candidate_config

class UpgradeTests(unittest.TestCase):
    def test_config(self):
        config = candidate_config()
        self.assertIn("MaxSessions 0", config)
        self.assertIn("PasswordAuthentication no", config)

    def test_expiry(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE accounts(username, protocol, expires_at)")
            db.executemany("INSERT INTO accounts VALUES (?, ?, ?)", [("a","ssh",10),("b","ssh",30),("c","vless",10)])
            self.assertEqual(expired_ssh_accounts(db, 20), [("a",)])

    def test_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "backup.db")
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            db.execute("CREATE TABLE sample(value)")
            db.execute("INSERT INTO sample VALUES (42)")
            db.commit()
            backup_database(db, path)
            with sqlite3.connect(path) as copy:
                self.assertEqual(copy.execute("SELECT value FROM sample").fetchone(), (42,))
            with self.assertRaises(FileExistsError):
                backup_database(db, path)
