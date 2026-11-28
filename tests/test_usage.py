import sqlite3
import unittest
from lib.usage import initialize_usage,record_sample,set_limits,admission_allowed
from lib.enforcement_plan import expiry_actions,online_summary

class UsageTests(unittest.TestCase):
    def test_usage(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize_usage(db)
        self.assertEqual(record_sample(db,"alice",100,"boot1"),0)
        set_limits(db,"alice",50,2)
        self.assertTrue(admission_allowed(db,"alice",1))
        self.assertFalse(admission_allowed(db,"alice",2))
        self.assertEqual(record_sample(db,"alice",150,"boot1"),50)
        self.assertFalse(admission_allowed(db,"alice",0))
        with self.assertRaises(ValueError):
            record_sample(db,"alice",1,"boot2")

    def test_expiry(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE accounts(username,protocol,expires_at,enabled)")
        db.execute("INSERT INTO accounts VALUES ('alice','ssh',100,1)")
        self.assertEqual(expiry_actions(db,100)[0]["action"],"revoke")

    def test_online(self):
        self.assertEqual(online_summary([("a",2,90),("b",1,10)],100),{"a":2,"b":None})
