import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
CLIENT_PATH = ROOT / "deployment" / "render-openvpn-client.py"
CLIENT_SPEC = importlib.util.spec_from_file_location("openvpn_client_renderer", CLIENT_PATH)
CLIENT = importlib.util.module_from_spec(CLIENT_SPEC)
CLIENT_SPEC.loader.exec_module(CLIENT)

class OpenVPNRendererTests(unittest.TestCase):
    def test_client_profile_can_require_account_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ca = root / "ca.crt"
            cert = root / "client.crt"
            key = root / "client.key"
            tls = root / "tls-crypt.key"
            ca.write_text("-----BEGIN CERTIFICATE-----\\nQQ==\\n-----END CERTIFICATE-----\\n")
            cert.write_text("-----BEGIN CERTIFICATE-----\\nQQ==\\n-----END CERTIFICATE-----\\n")
            key.write_text("-----BEGIN PRIVATE KEY-----\\nQQ==\\n-----END PRIVATE KEY-----\\n")
            tls.write_text("-----BEGIN OpenVPN Static key V1-----\\n" + ("0" * 32 + "\\n") * 16 + "-----END OpenVPN Static key V1-----\\n")
            args = SimpleNamespace(host="vpn.example.com", port=1194, transport="udp", server_name="server",
                                   ca=ca, cert=cert, key=key, tls_crypt=tls, auth_user_pass=True)
            profile = CLIENT.render(args)
            self.assertIn("auth-user-pass\\n", profile)
            self.assertIn("auth-nocache\\n", profile)

    def test_server_config_can_enable_subscription_authentication(self):
        result = subprocess.run([sys.executable, str(ROOT / "deployment" / "render-openvpn.py"),
                                 "--network", "10.8.0.0/24", "--port", "1194", "--transport", "udp",
                                 "--openvpn-version", "2.6", "--account-auth"],
                                check=True, capture_output=True, text=True)
        self.assertIn("auth-user-pass-verify /usr/local/libexec/modern-openvpn-auth via-file", result.stdout)
        self.assertIn("username-as-common-name", result.stdout)
        self.assertIn("management /run/openvpn-server/modern-udp.sock unix", result.stdout)
        self.assertIn("group openvpn-auth", result.stdout)

if __name__ == "__main__":
    unittest.main()
