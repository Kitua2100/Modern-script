import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from lib.openvpn_pki import (
    issue_client, issued_clients, renew_client, revoke_client,
    validate_client_name, validate_pki_directory, export_client_profile, reload_openvpn_instances,
)


class OpenVPNPKITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.pki = Path(self.temp.name) / "pki"
        self.pki.mkdir(mode=0o700)
        os.chmod(self.pki, 0o700)
        for folder in ("issued", "private"):
            (self.pki / folder).mkdir(mode=0o700)
        self.binary = Path(self.temp.name) / "easyrsa"
        self.binary.write_text("#!/bin/sh\nexit 0\n")
        self.binary.chmod(0o755)
        self.owner = os.getuid()
        self.renderer = Path(self.temp.name) / "render-openvpn-client.py"
        self.renderer.write_text("# trusted test renderer fixture\\n")
        self.renderer.chmod(0o644)

    def runner(self, args, **kwargs):
        command = args[1:]
        if command[0] == "build-client-full":
            name = command[1]
            (self.pki / "issued" / f"{name}.crt").write_text("certificate")
            (self.pki / "private" / f"{name}.key").write_text("private key")
        elif command[0] == "revoke":
            (self.pki / "crl.pem").write_text("crl")
            os.chmod(self.pki / "crl.pem", 0o600)
        return Mock(returncode=0)

    def test_name_validation(self):
        self.assertEqual(validate_client_name("alice_1"), "alice_1")
        for name in ("", "../alice", "alice bob", "a" * 33):
            with self.assertRaises(ValueError):
                validate_client_name(name)

    def test_pki_directory_requires_private_permissions(self):
        os.chmod(self.pki, 0o755)
        with self.assertRaises(PermissionError):
            validate_pki_directory(self.pki, owner_uid=self.owner)

    def test_issue_creates_private_artifacts_without_overwrite(self):
        result = issue_client(self.pki, "alice", runner=self.runner, binary=self.binary, owner_uid=self.owner)
        self.assertEqual(result["private_key"].stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            issue_client(self.pki, "alice", runner=self.runner, binary=self.binary, owner_uid=self.owner)

    def test_revoke_updates_crl(self):
        (self.pki / "issued" / "alice.crt").write_text("certificate")
        calls = []
        def runner(args, **kwargs):
            calls.append(args[1:])
            return self.runner(args, **kwargs)
        crl = revoke_client(self.pki, "alice", runner=runner, binary=self.binary, owner_uid=self.owner)
        self.assertTrue(crl.is_file())
        self.assertEqual(calls, [["revoke", "alice"], ["gen-crl"]])

    def test_renew_requires_existing_certificate(self):
        (self.pki / "issued" / "alice.crt").write_text("certificate")
        runner = Mock()
        renew_client(self.pki, "alice", runner=runner, binary=self.binary, owner_uid=self.owner)
        self.assertEqual(runner.call_args.args[0][1:], ["renew", "alice"])
        with self.assertRaises(FileNotFoundError):
            renew_client(self.pki, "missing", runner=runner, binary=self.binary, owner_uid=self.owner)


    def test_export_uses_existing_private_material_and_restricts_output(self):
        (self.pki / "ca.crt").write_text("ca")
        (self.pki / "issued" / "alice.crt").write_text("certificate")
        (self.pki / "private" / "alice.key").write_text("private key")
        (self.pki / "private" / "alice.key").chmod(0o600)
        tls = self.pki / "tls-crypt.key"
        tls.write_text("tls key")
        tls.chmod(0o600)
        output = self.pki / "alice.ovpn"

        def runner(args, **kwargs):
            self.assertIn("--key", args)
            self.assertIn(str(self.pki / "private" / "alice.key"), args)
            output.write_text("private profile")
            output.chmod(0o600)
            return Mock(returncode=0)

        result = export_client_profile(
            self.pki, "alice", host="vpn.example.com", port=1194,
            transport="udp", server_name="modern-vpn", tls_crypt=tls,
            output=output, owner_uid=self.owner, runner=runner,
            renderer_script=self.renderer,
        )
        self.assertEqual(result, output)
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)

    def test_export_rejects_existing_output_and_insecure_directory(self):
        (self.pki / "ca.crt").write_text("ca")
        (self.pki / "issued" / "alice.crt").write_text("certificate")
        (self.pki / "private" / "alice.key").write_text("private key")
        tls = self.pki / "tls-crypt.key"
        tls.write_text("tls key")
        tls.chmod(0o600)
        existing = self.pki / "existing.ovpn"
        existing.write_text("old")
        with self.assertRaises(ValueError):
            export_client_profile(self.pki, "alice", host="vpn.example.com",
                port=1194, transport="udp", server_name="modern-vpn",
                tls_crypt=tls, output=existing, owner_uid=self.owner)
        os.chmod(self.pki, 0o755)
        with self.assertRaises(PermissionError):
            export_client_profile(self.pki, "alice", host="vpn.example.com",
                port=1194, transport="udp", server_name="modern-vpn",
                tls_crypt=tls, output=self.pki / "new.ovpn", owner_uid=self.owner)

    def test_list_reports_revoked_and_valid_clients(self):
        (self.pki / "index.txt").write_text(
            "V\t20301231235959Z\t\t01\tunknown\t/CN=alice\n"
            "R\t20301231235959Z\t20261230120000Z\t02\tunknown\t/CN=bob\n"
        )
        self.assertEqual(issued_clients(self.pki, owner_uid=self.owner), [
            {"name": "alice", "status": "valid"}, {"name": "bob", "status": "revoked"}
        ])


    def test_revocation_restarts_only_active_managed_openvpn_listeners(self):
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            if args[1:3] == ["is-active", "--quiet"] and args[-1].endswith("modern-udp.service"):
                return Mock(returncode=3)
            return Mock(returncode=0)
        restarted = reload_openvpn_instances(runner=runner)
        self.assertEqual(restarted, ["openvpn-server@modern-tcp.service"])
        self.assertEqual(calls, [
            ["/usr/bin/systemctl", "is-active", "--quiet", "openvpn-server@modern-tcp.service"],
            ["/usr/bin/systemctl", "restart", "openvpn-server@modern-tcp.service"],
            ["/usr/bin/systemctl", "is-active", "--quiet", "openvpn-server@modern-udp.service"],
        ])


if __name__ == "__main__":
    unittest.main()
