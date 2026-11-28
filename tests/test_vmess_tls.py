import unittest
from lib.vmess_tls import build_tls_vmess,acme_bootstrap

class TLSTests(unittest.TestCase):
    def test_tls(self):
        config,nginx=build_tls_vmess("vpn.example.com",[])
        self.assertIn("listen 443 ssl;",nginx)
        self.assertIn("/etc/letsencrypt/live/vpn.example.com/privkey.pem",nginx)
        self.assertIn("TLSv1.2 TLSv1.3",nginx)
        self.assertIn("proxy_pass http://127.0.0.1:10086;",nginx)
        self.assertIn("return 301 https://vpn.example.com$request_uri;",nginx)
    def test_bootstrap(self):
        self.assertNotIn("proxy_pass",acme_bootstrap("vpn.example.com"))
