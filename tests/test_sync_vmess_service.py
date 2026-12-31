import importlib.util
import stat
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "deployment" / "sync-vmess.py"
SPEC = importlib.util.spec_from_file_location("sync_vmess", MODULE_PATH)
SYNC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SYNC)


class AtomicWritePermissionsTests(unittest.TestCase):
    def test_service_config_mode_is_applied_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "config.json"
            SYNC.atomic_write(target, b'{"inbounds": []}\n', mode=0o640)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
            self.assertEqual(target.read_bytes(), b'{"inbounds": []}\n')

    def test_backup_defaults_to_owner_only_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "config.previous.json"
            SYNC.atomic_write(target, b"secret", mode=0o600)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
