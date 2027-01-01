import unittest
from unittest import mock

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


if __name__ == "__main__":
    unittest.main()
