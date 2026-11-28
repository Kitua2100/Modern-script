"""Build an Xray test configuration for direct VLESS and Trojan over TLS."""
from ipaddress import ip_address
from pathlib import PurePosixPath

from lib.service_validation import xray_document
from lib.xray_config import candidate_inbound


def build_direct_tls(vless_clients, trojan_clients, *, listen, vless_port, trojan_port,
                     certificate, private_key):
    bind = ip_address(listen)
    if bind.is_unspecified or bind.is_multicast or bind.is_link_local or "%" in listen:
        raise ValueError("Select a specific unicast interface address")
    paths = (certificate, private_key)
    if any(not PurePosixPath(path).is_absolute() for path in paths):
        raise ValueError("TLS certificate and key paths must be absolute")

    inbounds = []
    for protocol, port, clients in (
        ("vless", vless_port, vless_clients),
        ("trojan", trojan_port, trojan_clients),
    ):
        clients = list(clients)
        if not clients:
            raise ValueError(f"At least one {protocol} client is required")
        if len({credential for _, credential in clients}) != len(clients):
            raise ValueError(f"Each {protocol} client must have a unique credential")
        inbound = candidate_inbound(protocol, port, clients)
        inbound["streamSettings"] = {
            "network": "raw",
            "security": "tls",
            "tlsSettings": {
                "minVersion": "1.2",
                "certificates": [{"certificateFile": str(certificate), "keyFile": str(private_key)}],
            },
        }
        inbounds.append(inbound)

    document = xray_document(inbounds)
    for inbound in document["inbounds"]:
        # Direct TLS listeners intentionally bind to the selected interface.
        inbound["listen"] = str(bind)
    return document
