import unittest
from unittest.mock import patch
from types import SimpleNamespace
from lib.ssh_inspect import inspect_identity

class InspectTest(unittest.TestCase):
    @patch("lib.ssh_inspect.pwd.getpwnam", side_effect=KeyError)
    def test_absent(self, lookup):
        self.assertEqual(inspect_identity("alice")["status"], "absent")

    @patch("lib.ssh_inspect.os.getgrouplist", return_value=[1001, 27])
    @patch("lib.ssh_inspect.grp.getgrgid")
    @patch("lib.ssh_inspect.pwd.getpwnam")
    def test_privileged_conflict(self, lookup, group, groups):
        lookup.return_value = SimpleNamespace(pw_gid=1001, pw_uid=1001, pw_shell="/usr/sbin/nologin")
        group.side_effect = lambda gid: SimpleNamespace(gr_name="msvpn_clients" if gid == 1001 else "sudo")
        self.assertEqual(inspect_identity("alice")["status"], "conflict")
