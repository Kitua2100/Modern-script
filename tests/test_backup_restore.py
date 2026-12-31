import importlib.util
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "deployment" / "backup-restore.py"
SPEC = importlib.util.spec_from_file_location("modern_backup_restore", MODULE_PATH)
BACKUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BACKUP)

class BackupArchiveSafetyTests(unittest.TestCase):
    def test_rejects_absolute_and_parent_traversal_paths(self):
        for name in ("/etc/passwd", "../etc/passwd", "root/../../etc/shadow"):
            with self.assertRaises(ValueError):
                BACKUP.safe_member_name(name)

    def test_extracts_regular_file_with_private_permissions(self):
        payload = b"private config"
        archive_data = io.BytesIO()
        with tarfile.open(fileobj=archive_data, mode="w") as archive:
            info = tarfile.TarInfo("etc/modern-script/config")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
        archive_data.seek(0)
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "restore"
            destination.mkdir(mode=0o700)
            with tarfile.open(fileobj=archive_data, mode="r:") as archive:
                BACKUP.extract_staged(archive, destination)
            target = destination / "etc/modern-script/config"
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_rejects_symlink_that_escapes_staging_root(self):
        archive_data = io.BytesIO()
        with tarfile.open(fileobj=archive_data, mode="w") as archive:
            info = tarfile.TarInfo("etc/escape")
            info.type = tarfile.SYMTYPE
            info.linkname = "../../etc/passwd"
            archive.addfile(info)
        archive_data.seek(0)
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "restore"
            destination.mkdir(mode=0o700)
            with tarfile.open(fileobj=archive_data, mode="r:") as archive:
                with self.assertRaises(ValueError):
                    BACKUP.extract_staged(archive, destination)

if __name__ == "__main__":
    unittest.main()
