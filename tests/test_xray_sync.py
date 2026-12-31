import importlib.util
import stat
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "deployment" / "sync-xray-ws.py"
SPEC = importlib.util.spec_from_file_location("sync_xray_ws", MODULE_PATH)
SYNC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SYNC)

class XrayAtomicWriteTests(unittest.TestCase):
    def test_atomic_write_sets_private_mode_and_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            SYNC.atomic_write(path, b"candidate", mode=0o600)
            self.assertEqual(path.read_bytes(), b"candidate")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_replacement_is_atomic_and_restrictive(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_bytes(b"old")
            path.chmod(0o644)
            SYNC.atomic_write(path, b"new", mode=0o600)
            self.assertEqual(path.read_bytes(), b"new")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

if __name__ == "__main__":
    unittest.main()
