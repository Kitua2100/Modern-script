from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SSHBannerAssetTests(unittest.TestCase):
    def test_banner_has_modernscript_branding_and_whatsapp_contact(self):
        banner = (ROOT / "assets" / "ssh-banner.txt").read_text(encoding="utf-8")
        self.assertIn("MODERNSCRIPT", banner)
        self.assertIn("FRANCIS TECH", banner)
        self.assertIn("https://wa.me/254717640862", banner)
        self.assertIn("SECURITY NOTICE", banner)

    def test_banner_is_plain_text_for_pre_authentication_ssh_clients(self):
        banner = (ROOT / "assets" / "ssh-banner.txt").read_text(encoding="utf-8")
        self.assertNotIn("<font", banner)
        self.assertNotIn("<p ", banner)
        self.assertNotIn("<b>", banner)
        self.assertTrue(banner.endswith("\n"))

    def test_installer_is_idempotent_and_updates_legacy_dropbear_setting(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "etc/ssh").mkdir(parents=True)
            (root / "etc/default").mkdir(parents=True)
            ssh_config = root / "etc/ssh/sshd_config"
            ssh_config.write_text(
                "Port 22\nBanner /old/banner\nPasswordAuthentication yes\n",
                encoding="utf-8",
            )
            dropbear = root / "etc/default/dropbear"
            dropbear.write_text('DROPBEAR_BANNER=""\n', encoding="utf-8")
            env = os.environ.copy()
            env["MODERNSCRIPT_ROOT"] = str(root)
            env["BASE"] = str(ROOT)
            command = (
                'source "$BASE/lib/banner.sh"; '
                'install_ssh_banner; install_ssh_banner'
            )
            result = subprocess.run(
                ["bash", "-c", command], env=env, text=True, capture_output=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            config = ssh_config.read_text(encoding="utf-8")
            self.assertEqual(
                sum(line.strip() == "Banner /etc/kyt.txt" for line in config.splitlines()),
                1,
            )
            self.assertNotIn("Banner /old/banner", config)
            self.assertIn("PasswordAuthentication yes", config)
            self.assertIn('DROPBEAR_BANNER="/etc/kyt.txt"', dropbear.read_text(encoding="utf-8"))
            installed = (root / "etc/kyt.txt").read_text(encoding="utf-8")
            self.assertIn("https://wa.me/254717640862", installed)


if __name__ == "__main__":
    unittest.main()
