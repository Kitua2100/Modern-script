import unittest
from lib.xray_config import PROTOCOLS, new_credential, candidate_inbound

class XrayTests(unittest.TestCase):
    def test_protocols(self):
        for protocol in PROTOCOLS:
            with self.subTest(protocol=protocol):
                credential = new_credential(protocol)
                inbound = candidate_inbound(protocol, 8443, [("alice", credential)])
                self.assertEqual(inbound["listen"], "127.0.0.1")
                self.assertEqual(inbound["protocol"], protocol)
                self.assertEqual(len(inbound["settings"]["clients"]), 1)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            candidate_inbound("unknown", 8443, [])
        with self.assertRaises(ValueError):
            candidate_inbound("vless", 22, [])
        with self.assertRaises(ValueError):
            candidate_inbound("vmess", 8443, [("alice", "invalid")])
        key = new_credential("trojan")
        with self.assertRaises(ValueError):
            candidate_inbound("trojan", 8443, [("alice", key), ("alice", key)])
