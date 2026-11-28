import unittest
from lib.vmess_ws import build_vmess
from lib.xray_config import new_credential

class VMessTests(unittest.TestCase):
    def test_matching_transport(self):
        config,nginx=build_vmess("vpn.example.com",[("alice",new_credential("vmess"))])
        inbound=config["inbounds"][0]
        self.assertEqual(inbound["streamSettings"]["wsSettings"]["path"],"/vmess")
        self.assertEqual(inbound["listen"],"127.0.0.1")
        self.assertIn("proxy_pass http://127.0.0.1:10086;",nginx)
        self.assertIn("location = /vmess",nginx)
    def test_invalid_path(self):
        with self.assertRaises(ValueError):
            build_vmess("vpn.example.com",[],"/bad;")
