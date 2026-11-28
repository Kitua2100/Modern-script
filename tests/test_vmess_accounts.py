import sqlite3
import unittest
import time
from lib.accounts import initialize,create_account,change_account
from lib.vmess_accounts import initialize_vmess,ensure_credential,active_clients,connection_link

class VMessAccountTests(unittest.TestCase):
    def test_lifecycle(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("PRAGMA foreign_keys=ON")
        initialize(db)
        initialize_vmess(db)
        expiry=int(time.time())+3600
        create_account(db,"alice","vmess","premium",expiry)
        key=ensure_credential(db,"alice")
        self.assertEqual(ensure_credential(db,"alice"),key)
        self.assertEqual(active_clients(db),[])
        change_account(db,"alice","activate")
        self.assertTrue(connection_link(db,"alice","vpn.example.com").startswith("vmess://"))
        self.assertEqual(active_clients(db,expiry),[])
        change_account(db,"alice","deactivate")
        self.assertEqual(active_clients(db),[])
        change_account(db,"alice","delete")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM vmess_credentials").fetchone()[0],0)
