import unittest
import sqlite3
import tempfile
from pathlib import Path
from lib.recovery import restore_to_new_file, firewall_review

class RecoveryTests(unittest.TestCase):
    def test_firewall(self):
        self.assertFalse(firewall_review([("tcp",8443)])["apply"])
        with self.assertRaises(ValueError):
            firewall_review([("tcp",2222)],2222)

    def test_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"source.db"
            target=Path(folder)/"target.db"
            db=sqlite3.connect(source)
            db.execute("CREATE TABLE sample(value)")
            db.execute("INSERT INTO sample VALUES (42)")
            db.commit()
            db.close()
            restore_to_new_file(source,target)
            copy=sqlite3.connect(target)
            self.assertEqual(copy.execute("SELECT value FROM sample").fetchone(),(42,))
            copy.close()
            with self.assertRaises(FileExistsError):
                restore_to_new_file(source,target)
