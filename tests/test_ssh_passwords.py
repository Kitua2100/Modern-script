import sqlite3
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from lib.ssh_passwords import (
    validate_password, change_password, reactivate_account,
    create_password_account,
)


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

    def test_create_uses_server_password_without_public_key(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE accounts(username, protocol, expires_at)")
        db.execute("INSERT INTO accounts VALUES ('alice','ssh',?)", (int(time.time()) + 3600,))
        identity = {"name": "msvpn_alice", "uid": 1001, "status": "policy-compatible"}
        with patch("lib.ssh_passwords._root"), \
             patch("lib.ssh_passwords.initialize_ownership"), \
             patch("lib.ssh_passwords.grp.getgrnam", return_value=SimpleNamespace(gr_mem=[])), \
             patch("lib.ssh_passwords.os.path.isfile", return_value=True), \
             patch("lib.ssh_passwords.inspect_identity", side_effect=[{"status": "absent"}, identity]), \
             patch("lib.ssh_passwords.register_created_identity"), \
             patch("lib.ssh_passwords.subprocess.run") as useradd, \
             patch("lib.ssh_passwords._run") as run:
            result = create_password_account(db, "alice", "a secure password phrase")
        self.assertEqual(result, identity)
        self.assertIn("msvpn_alice", useradd.call_args.args[0])
        self.assertEqual(run.call_args_list[0].args[0], ["/usr/sbin/chpasswd"])
        self.assertEqual(run.call_args_list[0].kwargs["input_text"], "msvpn_alice:a secure password phrase\n")
        self.assertEqual(run.call_args_list[1].args[0], ["/usr/sbin/passwd", "-l", "msvpn_alice"])
        self.assertEqual(run.call_args_list[-1].args[0], ["/usr/sbin/passwd", "-u", "msvpn_alice"])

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
