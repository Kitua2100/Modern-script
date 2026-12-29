import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib import database_path as database_module


class DatabasePathTests(unittest.TestCase):
    def test_uses_effective_administrator_home(self):
        with patch.object(database_module.os, "geteuid", return_value=0), \
             patch.object(database_module.pwd, "getpwuid") as getpwuid:
            getpwuid.return_value.pw_dir = "/root"
            self.assertEqual(database_module.database_path(),
                             Path("/root/.modern-script/accounts.db"))
            getpwuid.assert_called_once_with(0)

    def test_prepares_private_directory(self):
        with tempfile.TemporaryDirectory() as home:
            expected = Path(home) / ".modern-script"
            with patch.object(database_module.os, "geteuid", return_value=os.geteuid()), \
                 patch.object(database_module.pwd, "getpwuid") as getpwuid:
                getpwuid.return_value.pw_dir = home
                self.assertEqual(database_module.prepare_database_directory(), expected)
                self.assertEqual(expected.stat().st_mode & 0o777, 0o700)

    def test_rejects_database_symlink(self):
        with tempfile.TemporaryDirectory() as home:
            directory = Path(home) / ".modern-script"
            directory.mkdir(mode=0o700)
            target = directory / "target.db"
            target.write_bytes(b"")
            target.chmod(0o600)
            link = directory / "accounts.db"
            link.symlink_to(target)
            with patch.object(database_module.os, "geteuid", return_value=os.geteuid()), \
                 patch.object(database_module.pwd, "getpwuid") as getpwuid:
                getpwuid.return_value.pw_dir = home
                with self.assertRaises(PermissionError):
                    database_module.prepare_database()


if __name__ == "__main__":
    unittest.main()
