import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


REPO = Path(__file__).resolve().parents[1]


class DomainSetupTests(unittest.TestCase):
    def test_interactive_domain(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            clients = root / "clients.json"
            clients.write_text(json.dumps({
                "vmess": {"test": "78f19a08-d926-4016-81c7-7582f618c21f"},
                "vless": {"test": "ca741a47-6ec4-4553-aae0-7cd6c98375db"},
                "trojan": {"test": "a" * 40},
            }), encoding="utf-8")
            output = root / "candidate"
            command = ["bash", str(REPO / "genz.sh"), "--setup", str(clients), str(output)]

            for answer in ("", "https://vpn.example.com/\n"):
                rejected = subprocess.run(command, input=answer, text=True, capture_output=True)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertFalse(output.exists())

            result = subprocess.run(command, input="VPN.Example.com\n", text=True,
                                    capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Enter your VPN domain name", result.stdout)
            nginx = (output / "nginx.conf").read_text(encoding="utf-8")
            self.assertIn("server_name vpn.example.com;", nginx)
            self.assertIn("/etc/letsencrypt/live/vpn.example.com/", nginx)
            self.assertNotIn("listen 80;", nginx)
            self.assertIn("proxy_pass http://127.0.0.1:10089;", nginx)
            bootstrap = (output / "nginx-http.conf").read_text(encoding="utf-8")
            self.assertIn("listen 80;", bootstrap)
            self.assertNotIn("ssl_certificate", bootstrap)
            config = json.loads((output / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(config["inbounds"][0]["port"], 10089)
            self.assertTrue(all(item["listen"] == "127.0.0.1" for item in config["inbounds"]))
