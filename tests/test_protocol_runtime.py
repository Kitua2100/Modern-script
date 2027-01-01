import sqlite3
import time
import unittest
from unittest import mock

from lib.accounts import initialize, create_account
from lib.vmess_accounts import initialize_vmess
from lib.xray_accounts import initialize_xray_accounts

from lib import protocol_runtime


class ProtocolRuntimeTests(unittest.TestCase):
    @mock.patch("lib.protocol_runtime._run")
    def test_wireguard_requires_loaded_sync_and_active_interface(self, run):
        run.side_effect = [
            mock.Mock(stdout="loaded"),
            mock.Mock(stdout="active"),
        ]
        self.assertTrue(protocol_runtime.require_protocol_ready("wireguard"))
        self.assertEqual(run.call_count, 2)

    @mock.patch("lib.protocol_runtime._run")
    def test_shadowsocks_requires_loaded_sync_and_active_timer(self, run):
        run.side_effect = [
            mock.Mock(stdout="loaded"),
            mock.Mock(stdout="active"),
        ]
        self.assertTrue(protocol_runtime.require_protocol_ready("shadowsocks"))
        self.assertEqual(run.call_count, 2)

    @mock.patch("lib.protocol_runtime._run")
    def test_reconcile_skips_uninstalled_adapter_only_when_optional(self, run):
        run.return_value = mock.Mock(stdout="not-found")
        self.assertFalse(protocol_runtime.reconcile_protocol("wireguard", required=False))
        with self.assertRaises(RuntimeError):
            protocol_runtime.reconcile_protocol("wireguard")
        
    @mock.patch("lib.protocol_runtime._run")
    def test_reconcile_starts_the_protocol_unit(self, run):
        run.side_effect = [mock.Mock(stdout="loaded"), mock.Mock(stdout="")]
        self.assertTrue(protocol_runtime.reconcile_protocol("shadowsocks"))
        self.assertEqual(run.call_args.args[0][-1], "modern-shadowsocks-sync.service")

    def test_unknown_protocol_is_rejected(self):
        with self.assertRaises(ValueError):
            protocol_runtime.require_protocol_ready("openvpn")


    @mock.patch("lib.protocol_runtime.require_protocol_ready")
    def test_xray_protocols_provision_database_credentials(self, ready):
        db = sqlite3.connect(":memory:")
        db.execute("PRAGMA foreign_keys=ON")
        initialize(db)
        initialize_vmess(db)
        initialize_xray_accounts(db)
        expiry = int(time.time()) + 3600
        for username, protocol in (("vm", "vmess"), ("vl", "vless"), ("tr", "trojan")):
            create_account(db, username, protocol, "premium", expiry)
            protocol_runtime.provision_protocol_account(db, protocol, username)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM vmess_credentials").fetchone()[0], 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM xray_credentials").fetchone()[0], 2)
        ready.assert_has_calls([mock.call("vmess"), mock.call("vless"), mock.call("trojan")])
        db.close()

    @mock.patch("lib.protocol_runtime._run")
    @mock.patch("lib.protocol_runtime._unit_loaded", return_value=True)
    def test_xray_protocols_share_reconciler(self, loaded, run):
        for protocol in ("vmess", "vless", "trojan"):
            self.assertTrue(protocol_runtime.reconcile_protocol(protocol))
        self.assertEqual(run.call_count, 3)
        self.assertTrue(all(call.args[0][-1] == "modern-xray-ws-sync.service" for call in run.call_args_list))


if __name__ == "__main__":
    unittest.main()
