import unittest
from lib.ssh_policy import system_username, validate_subscription, verify_managed_identity

class SSHPolicyTest(unittest.TestCase):
    def test_namespace(self):
        self.assertEqual(system_username("alice"), "msvpn_alice")
        for name in ("root;id", "../alice", "-root", "A", ""):
            with self.assertRaises(ValueError):
                system_username(name)

    def test_subscription(self):
        validate_subscription("ssh", 1, 200, now=100)
        for args in (("ssh", 0, 200), ("ssh", 1, 100), ("vless", 1, 200)):
            with self.assertRaises(ValueError):
                validate_subscription(*args, now=100)

    def test_identity(self):
        self.assertTrue(verify_managed_identity("msvpn_alice", 1001, "msvpn_clients", [], "/usr/sbin/nologin"))
        for args in (("root", 0, "root", [], "/bin/bash"), ("msvpn_alice", 1001, "msvpn_clients", ["sudo"], "/usr/sbin/nologin"), ("msvpn_alice", 1001, "msvpn_clients", [], "/bin/bash")):
            with self.assertRaises(ValueError):
                verify_managed_identity(*args)
