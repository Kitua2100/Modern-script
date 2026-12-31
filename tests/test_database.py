import sqlite3
import unittest
from lib.database import initialize_all
from lib.admin_views import dashboard_counts

class DatabaseTests(unittest.TestCase):
    def test_initialize(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize_all(db)
        initialize_all(db)
        names={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"accounts","account_audit","ssh_ownership","usage","reseller_assignments","xray_credentials","wireguard_peers","shadowsocks_credentials","openvpn_credentials"} <= names)
        self.assertEqual(dashboard_counts(db,100),{})
