import subprocess
import sys
import unittest
from pathlib import Path

RENDERER = Path(__file__).resolve().parents[1] / "deployment/render-openvpn.py"


class OpenVPNListenerTests(unittest.TestCase):
    def render(self, *options):
        return subprocess.run([
            sys.executable, str(RENDERER), "--network", "10.81.0.0/24",
            "--port", "1194", "--transport", "tcp", "--openvpn-version", "2.6",
            *options,
        ], capture_output=True, text=True)

    def test_default_and_isolated_paths(self):
        default = self.render()
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertIn("ca /etc/openvpn/server/modern-script/ca.crt", default.stdout)
        self.assertNotIn("\nlocal ", "\n" + default.stdout)
        isolated = self.render("--listen", "127.0.0.1", "--pki-dir", "/tmp/vpn-pki")
        self.assertEqual(isolated.returncode, 0, isolated.stderr)
        self.assertIn("local 127.0.0.1\n", isolated.stdout)
        self.assertIn("crl-verify /tmp/vpn-pki/crl.pem", isolated.stdout)

    def test_invalid_paths_and_wildcard_addresses_are_rejected(self):
        for options in (
            ("--pki-dir", "/tmp/../other"),
            ("--pki-dir", "/tmp/a\nlocal 0.0.0.0"),
            ("--listen", "0.0.0.0"),
            ("--listen", "unexpected.example"),
        ):
            result = self.render(*options)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
