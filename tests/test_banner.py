from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
