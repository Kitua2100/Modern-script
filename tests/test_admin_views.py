import unittest
import sqlite3
from lib.admin_views import telegram_command,dashboard_counts,initialize_resellers,reseller_accounts

class AdminTests(unittest.TestCase):
    def test_telegram(self):
        update={"message":{"from":{"id":42},"chat":{"id":42,"type":"private"},"text":"/status"}}
        self.assertEqual(telegram_command(update,{42}),"/status")
        self.assertIsNone(telegram_command(update,{43}))
        update["message"]["chat"]["type"]="group"
        self.assertIsNone(telegram_command(update,{42}))

    def test_views(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE accounts(username,protocol,expires_at,enabled)")
        db.executemany("INSERT INTO accounts VALUES (?,?,?,?)",[("alice","ssh",200,1),("bob","ssh",50,1)])
        initialize_resellers(db)
        db.execute("INSERT INTO reseller_assignments VALUES ('alice','r1')")
        self.assertEqual(dashboard_counts(db,100),{"enabled":1,"expired":1})
        self.assertEqual(len(reseller_accounts(db,"r1")),1)
        self.assertEqual(reseller_accounts(db,"r2"),[])
