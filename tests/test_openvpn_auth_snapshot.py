import base64
import importlib.util
import time
import unittest
from pathlib import Path
from lib.openvpn_accounts import _password_record

MODULE_PATH = Path(__file__).resolve().parents[1] / "deployment" / "modern-openvpn-auth.py"
SPEC = importlib.util.spec_from_file_location("modern_openvpn_auth", MODULE_PATH)
AUTH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUTH)

class OpenVPNAuthSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.password = "secure-test-password-123"
        salt, digest = _password_record(self.password)
        self.snapshot = {"format": 1, "users": {"alice": {
            "salt": base64.b64encode(salt).decode("ascii"),
            "password_hash": base64.b64encode(digest).decode("ascii"),
            "expires_at": int(time.time()) + 3600}}}

    def test_accepts_correct_active_credentials(self):
        self.assertTrue(AUTH.verify_snapshot(self.snapshot, "alice", self.password))

    def test_rejects_wrong_password_and_expired_subscription(self):
        self.assertFalse(AUTH.verify_snapshot(self.snapshot, "alice", "wrong-password"))
        self.snapshot["users"]["alice"]["expires_at"] = int(time.time()) - 1
        self.assertFalse(AUTH.verify_snapshot(self.snapshot, "alice", self.password))

    def test_rejects_missing_user_and_malformed_snapshot(self):
        self.assertFalse(AUTH.verify_snapshot(self.snapshot, "bob", self.password))
        self.assertFalse(AUTH.verify_snapshot({"format": 2, "users": {}}, "alice", self.password))

if __name__ == "__main__":
    unittest.main()
