import unittest
import base64
from lib.vpn_transport import openvpn_plan, wireguard_peer, websocket_settings, tls_plan

class TransportTests(unittest.TestCase):
    def test_openvpn(self):
        self.assertEqual(openvpn_plan("10.8.0.0/24")["server"],"10.8.0.0 255.255.255.0")
        with self.assertRaises(ValueError):
            openvpn_plan("8.8.8.0/24")

    def test_wireguard(self):
        key=base64.b64encode(bytes(range(32))).decode()
        self.assertEqual(wireguard_peer(key,"10.9.0.2")["AllowedIPs"],"10.9.0.2/32")
        with self.assertRaises(ValueError):
            wireguard_peer(key,"8.8.8.8")

    def test_websocket(self):
        self.assertEqual(websocket_settings("/vpn")["network"],"ws")
        with self.assertRaises(ValueError):
            websocket_settings("/vpn\ninvalid")

    def test_tls(self):
        self.assertEqual(tls_plan("VPN.example.com")["domain"],"vpn.example.com")
        with self.assertRaises(ValueError):
            tls_plan("../invalid")
