import sqlite3
import unittest
from unittest.mock import patch

from lib.ssh_passwords import validate_password, change_password, reactivate_account


class PasswordSSHTests(unittest.TestCase):
    def test_password_policy(self):
        self.assertEqual(validate_password("correct horse battery staple"), "correct horse battery staple")
        for value in ("short", "line\nbreak12345", "bad:separator123"):
            with self.assertRaises(ValueError):
                validate_password(value)

    def test_password_reset_preserves_locked_state(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch("lib.ssh_passwords._root"), \
             patch("lib.ssh_passwords._owned", return_value=("msvpn_alice", {})), \
             patch("lib.ssh_passwords._is_locked", return_value=True), \
             patch("lib.ssh_passwords._run") as run:
            change_password(db, "alice", "a secure replacement password")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0], ["/usr/sbin/chpasswd"])
        self.assertEqual(run.call_args_list[1].args[0], ["/usr/sbin/passwd", "-l", "msvpn_alice"])
        self.assertNotIn("a secure replacement password", repr(run.call_args_list[0].args[0]))

    def test_reactivation_rejects_expired_account(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE accounts(username, protocol, enabled, expires_at)")
        db.execute("INSERT INTO accounts VALUES ('alice','ssh',0,100)")
        with patch("lib.ssh_passwords._root"), \
             patch("lib.ssh_passwords._owned", return_value=("msvpn_alice", {})), \
             patch("lib.ssh_passwords._is_locked", return_value=True), \
             patch("lib.ssh_passwords._run") as run:
            with self.assertRaises(ValueError):
                reactivate_account(db, "alice", now=100)
        run.assert_not_called()
