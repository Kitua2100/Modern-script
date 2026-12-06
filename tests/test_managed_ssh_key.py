import base64
import runpy
import struct
import unittest
from pathlib import Path

from lib.ssh_config import candidate_config

key_line = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "deployment" / "manage-ssh.py")
)["key_line"]


class ManagedSSHKeyTests(unittest.TestCase):
    def test_key_has_utc_expiry_and_exact_forwarding_target(self):
        blob = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + bytes(range(32))
        key = "ssh-ed25519 " + base64.b64encode(blob).decode("ascii")
        line, fingerprint = key_line(key + " comment", "::1", 80, 1700000000)
        self.assertEqual(
            line,
            'restrict,port-forwarding,permitopen="[::1]:80",expiry-time="20231114221320Z" '
            + key + "\n",
        )
        self.assertTrue(fingerprint.startswith("SHA256:"))
        for address, port in (("example.com", 80), ("fe80::1%eth0", 80), ("127.0.0.1", 0)):
            with self.assertRaises(ValueError):
                key_line(key, address, port, 1700000000)

    def test_match_block_restricts_separate_key_provider(self):
        config = candidate_config()
        self.assertIn("Match Group msvpn_clients", config)
        self.assertIn("AuthorizedKeysFile /etc/modern-script/ssh-keys/%u", config)
        self.assertIn("AllowStreamLocalForwarding no", config)
        self.assertIn("MaxSessions 0", config)
        self.assertTrue(config.endswith("Match all\n"))
