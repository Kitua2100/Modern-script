import unittest
from lib.enforcement_plan import online_summary

class RegressionTests(unittest.TestCase):
    def test_duplicate_stale(self):
        with self.assertRaises(ValueError):
            online_summary([("alice",1,99),("alice",1,1)],100)
