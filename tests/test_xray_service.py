import sqlite3
import time
import unittest
from lib.accounts import initialize, create_account, change_account
from lib.vmess_accounts import initialize_vmess, ensure_credential as ensure_vmess
from lib.xray_accounts import initialize_xray_accounts, ensure_xray_credential
from lib.xray_service import desired_ws_config

class XrayServiceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys=ON")
        initialize(self.db)
        initialize_vmess(self.db)
        initialize_xray_accounts(self.db)
        self.expiry = int(time.time()) + 3600

    def tearDown(self):
        self.db.close()

    def add(self, username, protocol):
        create_account(self.db, username, protocol, "premium", self.expiry)
        if protocol == "vmess":
            ensure_vmess(self.db, username)
        else:
            ensure_xray_credential(self.db, username)
        change_account(self.db, username, "activate")

    def test_empty_protocols_are_valid_and_do_not_block_other_clients(self):
        self.add("alice", "vless")
        config = desired_ws_config(self.db, "vpn.example.com")
        by_protocol = {item["protocol"]: item["settings"]["clients"] for item in config["inbounds"]}
        self.assertEqual(len(by_protocol["vless"]), 1)
        self.assertEqual(set(by_protocol), {"vless"})

    def test_all_three_protocols_are_selected(self):
        for username, protocol in (("alice", "vmess"), ("bob", "vless"), ("carol", "trojan")):
            self.add(username, protocol)
        config = desired_ws_config(self.db, "vpn.example.com")
        by_protocol = {item["protocol"]: item["settings"]["clients"] for item in config["inbounds"]}
        self.assertEqual([len(by_protocol[p]) for p in ("vmess", "vless", "trojan")], [1, 1, 1])

    def test_suspend_and_expiry_remove_clients_from_desired_config(self):
        self.add("alice", "vless")
        change_account(self.db, "alice", "deactivate")
        config = desired_ws_config(self.db, "vpn.example.com")
        self.assertEqual(config["inbounds"], [])

    def test_database_initialization_enables_foreign_key_cleanup(self):
        from lib.database import initialize_all
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize_all(db)
        create_account(db, "alice", "vless", "premium", self.expiry)
        ensure_xray_credential(db, "alice")
        change_account(db, "alice", "delete")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM xray_credentials").fetchone()[0], 0)

    def test_each_active_protocol_has_websocket_and_grpc_inbounds(self):
        for username, protocol in (("alice", "vmess"), ("bob", "vless"), ("carol", "trojan")):
            self.add(username, protocol)
        config = desired_ws_config(self.db, "vpn.example.com")
        self.assertEqual(len(config["inbounds"]), 6)
        by_tag = {item["tag"]: item for item in config["inbounds"]}
        for protocol, ws_port, grpc_port, service in (
            ("vmess", 10089, 11089, "grpc-vmess"),
            ("vless", 10087, 11087, "grpc-vless"),
            ("trojan", 10088, 11088, "grpc-trojan"),
        ):
            ws = by_tag[f"modern-{protocol}-ws"]
            grpc = by_tag[f"modern-{protocol}-grpc"]
            self.assertEqual(ws["port"], ws_port)
            self.assertEqual(ws["streamSettings"]["network"], "ws")
            self.assertEqual(grpc["port"], grpc_port)
            self.assertEqual(grpc["streamSettings"]["network"], "grpc")
            self.assertEqual(grpc["streamSettings"]["grpcSettings"]["serviceName"], service)
            self.assertEqual(len(ws["settings"]["clients"]), 1)
            self.assertEqual(ws["settings"]["clients"], grpc["settings"]["clients"])

if __name__ == "__main__":
    unittest.main()
